"""Differential‑diagnosis engine with source‑level tempering and early‑stop."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Dict

import yaml

from .events import Dataset
from .primitives import PRIMITIVES, Context, ObsResult, build_context

KB_DIR = Path(__file__).resolve().parent.parent / "kb"
P_CLIP = (0.02, 0.98)

# ----- hyper‑parameters -------------------------------------------------------
FLIP_SAFETY_BUFFER = 0.25  # kept for compatibility with status module


# ----- utility functions -------------------------------------------------------
def load_kb(name: str = "telco") -> dict[str, Any]:
    return yaml.safe_load((KB_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def find_case(case_id: str) -> dict[str, Any]:
    for f in KB_DIR.glob("*.yaml"):
        kb = yaml.safe_load(f.read_text(encoding="utf-8"))
        if case_id in kb.get("cases", {}):
            return kb["cases"][case_id]
    raise KeyError(case_id)


def entropy(p: dict[str, float]) -> float:
    return -sum(v * math.log2(v) for v in p.values() if v > 0)


# ----- data structures --------------------------------------------------------
@dataclass
class Measured:
    obs_id: str
    question: str
    sources: List[str]
    result: ObsResult
    reliability: float
    quality_factor: float = 1.0

    @property
    def c(self) -> float:
        """Effective probability that the measured value is correct.

        ``quality_factor`` (see :mod:`evidence`) shrinks a measurement whose
        sensor is frozen, stale or otherwise suspicious.  It never turns a
        measurement into its opposite and never turns ``None`` into absence.
        """
        if self.result.value is None:
            return 0.5
        base = 0.5 + (self.result.confidence - 0.5) * self.reliability
        return min(0.99, max(0.5, 0.5 + (base - 0.5) * self.quality_factor))


@dataclass
class Round:
    index: int
    sources: List[str]
    added_source: str | None
    new_obs: List[str]
    posterior: dict[str, float]
    posterior_uniform: dict[str, float]
    critique: dict[str, Any]
    eig: dict[str, float] = field(default_factory=dict)
    next_source: str | None = None


class Investigation:
    def __init__(
        self,
        case_id: str,
        case: dict[str, Any],
        ctx: Context,
        measured: dict[str, Measured],
        rounds: List[Round],
    ):
        self.case_id = case_id
        self.case = case
        self.ctx = ctx
        self.measured = measured
        self.rounds = rounds
        self.early_stopped: bool = False

    @property
    def final(self) -> Round:
        return self.rounds[-1]

    @property
    def verdict(self) -> str:
        return max(self.final.posterior, key=self.final.posterior.get)

    def stop_round(self) -> int:
        for r in self.rounds:
            if r.critique.get("accept"):
                return r.index
        return self.rounds[-1].index


class Engine:
    def __init__(
        self,
        ds: Dataset,
        case: dict[str, Any] | None = None,
        early_stop: bool = False,
        quality: bool = True,
        temper: bool = True,
    ):
        self.ds = ds
        embedded = ds.meta.get("kb") if isinstance(ds.meta.get("kb"), dict) else None
        self.case = case or embedded or find_case(ds.case)
        self.ctx = build_context(ds, self.case)
        self.hyps: dict[str, dict] = self.case["hypotheses"]
        self.obs_defs: dict[str, dict] = self.case["observations"]
        self._cache: dict[str, Measured] = {}
        self._quality: dict[str, dict[str, Any]] = {}
        self.quality = quality
        self.temper = temper
        self.early_stop = early_stop

    # ---------------------------------------------------------------- evidence
    def reliability(self, sources: List[str]) -> float:
        rel = [self.ds.sources[s].reliability for s in sources if s in self.ds.sources]
        return min(rel) if rel else 0.0

    def measure(self, obs_id: str) -> Measured:
        if obs_id not in self._cache:
            d = self.obs_defs[obs_id]
            missing = [s for s in d["sources"] if s not in self.ds.sources]
            if missing:
                res = ObsResult(
                    None,
                    0.5,
                    f"Source(s) {missing} not available."
                )
            else:
                try:
                    res = PRIMITIVES[d["primitive"]](self.ctx, **d.get("params", {}))
                except Exception as e:
                    # Record the exception text for data‑quality tracking
                    msg = f"Could not evaluate ({type(e).__name__}: {e})."
                    self.ds.quality.append(msg)
                    res = ObsResult(
                        None,
                        0.5,
                        msg,
                    )
            self._cache[obs_id] = Measured(
                obs_id,
                d["question"],
                d["sources"],
                res,
                self.reliability(d["sources"]),
            )
            if self.quality:
                from .evidence import assess_measurement

                rec = assess_measurement(self, self._cache[obs_id])
                self._quality[obs_id] = rec
                self._cache[obs_id].quality_factor = rec["factor"]
        return self._cache[obs_id]

    def expects(self, h: str, obs_id: str) -> float:
        p = self.hyps[h].get("expects", {}).get(obs_id, 0.5)
        return min(P_CLIP[1], max(P_CLIP[0], p))

    def _source_weight(self, source: str, source_counts: dict[str, int]) -> float:
        """Current implementation does not apply tempering; weight is always 1."""
        return 1.0

    def likelihood(self, h: str, m: Measured, value: bool | None = None, c: float | None = None) -> float:
        value = m.result.value if value is None else value
        c = m.c if c is None else c
        if value is None:
            return 1.0
        p = self.expects(h, m.obs_id)
        p_true = c * p + (1 - c) * (1 - p)
        return p_true if value else 1 - p_true

    def posterior(self, measured: List[Measured], uniform: bool = False) -> dict[str, float]:
        """Exact Bayes posterior.

        When ``temper`` is on, correlated observations are down-weighted by
        :func:`evidence.aggregate_log_likelihood` so ten alarms from one event
        are not ten independent confirmations.  The tempered result is a
        conservative heuristic, not a calibrated probability.
        """
        if self.temper:
            from .evidence import aggregate_log_likelihood

            logp: dict[str, float] = {}
            for h, hd in self.hyps.items():
                lp = 0.0 if uniform else math.log(hd["prior"])
                logp[h] = lp + aggregate_log_likelihood(self, h, measured)
        else:
            logp = {}
            for h, hd in self.hyps.items():
                lp = 0.0 if uniform else math.log(hd["prior"])
                for m in measured:
                    lp += math.log(self.likelihood(h, m))
                logp[h] = lp
        mx = max(logp.values())
        w = {h: math.exp(v - mx) for h, v in logp.items()}
        z = sum(w.values())
        return {h: v / z for h, v in w.items()}

    def evidence_quality(self) -> list[dict[str, Any]]:
        """Quality records for every measurement taken so far (cached)."""
        if not self._quality:
            from .evidence import assessment

            for o in self._cache:
                self._quality[o] = assessment(self, [self._cache[o]])[0]
        return [self._quality[o] for o in self._cache if o in self._quality]

    def log_lr(self, h: str, m: Measured, against: dict[str, float]) -> float:
        """Log‑likelihood ratio of h versus the posterior‑weighted mixture of others."""
        others = {k: v for k, v in against.items() if k != h}
        z = sum(others.values()) or 1.0
        mix = sum(v / z * self.likelihood(k, m) for k, v in others.items())
        return math.log(self.likelihood(h, m) / mix) if mix > 0 else 0.0

    # ---------------------------------------------------------------- planning
    def obs_for_sources(self, sources: set[str]) -> List[str]:
        return [
            o
            for o, d in self.obs_defs.items()
            if set(d["sources"]) <= sources
        ]

    def expected_info_gain(
        self,
        current: dict[str, float],
        measured: List[Measured],
        new_obs: List[str],
        source: str,
    ) -> float:
        if not new_obs:
            return 0.0
        c0 = min(0.95, 0.5 + 0.4 * self.ds.sources[source].reliability) if source in self.ds.sources else 0.5
        h0 = entropy(current)
        if len(new_obs) > 8:
            return self._eig_sampled(current, new_obs, c0, h0)
        exp_h = 0.0
        for outcome in itertools.product([True, False], repeat=len(new_obs)):
            joint: dict[str, float] = {}
            for h, ph in current.items():
                l = ph
                for o, v in zip(new_obs, outcome):
                    p = self.expects(h, o)
                    pt = c0 * p + (1 - c0) * (1 - p)
                    l *= pt if v else 1 - pt
                joint[h] = l
            po = sum(joint.values())
            if po <= 0:
                continue
            exp_h += po * entropy({h: v / po for h, v in joint.items()})
        return max(0.0, h0 - exp_h)

    def _eig_sampled(
        self,
        current: dict[str, float],
        new_obs: List[str],
        c0: float,
        h0: float,
        n: int = 150,
    ) -> float:
        import numpy as np

        rng = np.random.default_rng(0)
        hs = list(current)
        prior = np.array([current[h] for h in hs])
        p = np.array([[self.expects(h, o) for o in new_obs] for h in hs])
        pt = c0 * p + (1 - c0) * (1 - p)
        logpt, lognt = np.log(pt), np.log(1 - pt)
        exp_h = 0.0
        for _ in range(n):
            h_true = rng.choice(len(hs), p=prior / prior.sum())
            outcome = rng.random(len(new_obs)) < pt[h_true]
            logpost = np.log(prior + 1e-300) + np.where(outcome, logpt, lognt).sum(axis=1)
            post = np.exp(logpost - logpost.max())
            post /= post.sum()
            exp_h += -(post[post > 0] * np.log2(post[post > 0])).sum()
        return max(0.0, h0 - exp_h / n)

    # ---------------------------------------------------------------- main loop
    def run(self) -> Investigation:
        from .house import critique  # local import to avoid circular dependency

        available = set(self.case.get("initial_sources", [])) & set(self.ds.sources)
        all_sources = {
            s
            for d in self.obs_defs.values()
            for s in d["sources"]
        } & set(self.ds.sources)

        rounds: List[Round] = []
        done_obs: List[str] = []
        added: str | None = None

        while True:
            new = [
                o
                for o in self.obs_for_sources(available)
                if o not in done_obs
            ]
            for o in new:
                self.measure(o)
            done_obs += new
            measured = [self._cache[o] for o in done_obs]
            post = self.posterior(measured)
            post_u = self.posterior(measured, uniform=True)

            remaining = sorted(all_sources - available)
            eig: dict[str, float] = {}
            for s in remaining:
                cand = [
                    o
                    for o in self.obs_for_sources(available | {s})
                    if o not in done_obs
                ]
                eig[s] = round(self.expected_info_gain(post, measured, cand, s), 4)

            nxt = max(eig, key=eig.get) if eig else None
            crit = critique(self, post, post_u, measured, available, eig)

            rounds.append(
                Round(
                    len(rounds),
                    sorted(available),
                    added,
                    new,
                    post,
                    post_u,
                    crit,
                    eig,
                    nxt,
                )
            )

            # early‑stop handling: only stop early if accepted AND no remaining
            # collectible source holds an untested strong falsifier of the leader
            if crit.get("accept") and self.early_stop and nxt is not None:
                leader = crit["leader"]
                has_untested_falsifier = any(
                    o not in done_obs
                    and set(d["sources"]) <= all_sources
                    and (self.expects(leader, o) >= 0.80 or self.expects(leader, o) <= 0.20)
                    for o, d in self.obs_defs.items()
                )
                if not has_untested_falsifier:
                    inv = Investigation(
                        self.ds.case,
                        self.case,
                        self.ctx,
                        dict(self._cache),
                        rounds,
                    )
                    inv.early_stopped = True
                    return inv

            if nxt is None:
                break
            available.add(nxt)
            added = nxt

        inv = Investigation(
            self.ds.case,
            self.case,
            self.ctx,
            dict(self._cache),
            rounds,
        )
        inv.early_stopped = False
        return inv


def investigate(ds: Dataset) -> Investigation:
    return Engine(ds).run()

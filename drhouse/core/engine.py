"""Differential-diagnosis engine.

Pipeline per round:
  1. compute every observation whose sources are available
  2. Bayesian update of all hypotheses (soft evidence weighted by confidence x source reliability)
  3. Dr. House critique of the leader
  4. pick the next data source by expected information gain
The obvious hypothesis typically leads in round 0 (high prior) and falls as
discriminating evidence arrives.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .events import Dataset
from .primitives import PRIMITIVES, Context, ObsResult, build_context

KB_DIR = Path(__file__).resolve().parent.parent / "kb"
P_CLIP = (0.02, 0.98)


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


@dataclass
class Measured:
    obs_id: str
    question: str
    sources: list[str]
    result: ObsResult
    reliability: float

    @property
    def c(self) -> float:
        """Effective probability that the measured value is right."""
        if self.result.value is None:
            return 0.5
        return min(0.99, max(0.5, 0.5 + (self.result.confidence - 0.5) * self.reliability))


@dataclass
class Round:
    index: int
    sources: list[str]
    added_source: str | None
    new_obs: list[str]
    posterior: dict[str, float]
    posterior_uniform: dict[str, float]
    critique: dict[str, Any]
    eig: dict[str, float] = field(default_factory=dict)
    next_source: str | None = None


@dataclass
class Investigation:
    case_id: str
    case: dict[str, Any]
    ctx: Context
    measured: dict[str, Measured]
    rounds: list[Round]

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
    def __init__(self, ds: Dataset, case: dict[str, Any] | None = None):
        self.ds = ds
        self.case = case or find_case(ds.case)
        self.ctx = build_context(ds, self.case)
        self.hyps: dict[str, dict] = self.case["hypotheses"]
        self.obs_defs: dict[str, dict] = self.case["observations"]
        self._cache: dict[str, Measured] = {}

    # ---------------------------------------------------------------- evidence
    def reliability(self, sources: list[str]) -> float:
        rel = [self.ds.sources[s].reliability for s in sources if s in self.ds.sources]
        return min(rel) if rel else 0.0

    def measure(self, obs_id: str) -> Measured:
        if obs_id not in self._cache:
            d = self.obs_defs[obs_id]
            missing = [s for s in d["sources"] if s not in self.ds.sources]
            if missing:
                res = ObsResult(None, 0.5, f"Source(s) {missing} not available.")
            else:
                try:
                    res = PRIMITIVES[d["primitive"]](self.ctx, **d.get("params", {}))
                except Exception as e:  # robust to malformed / missing data
                    res = ObsResult(None, 0.5, f"Could not evaluate ({type(e).__name__}: {e}).")
            self._cache[obs_id] = Measured(obs_id, d["question"], d["sources"], res, self.reliability(d["sources"]))
        return self._cache[obs_id]

    def expects(self, h: str, obs_id: str) -> float:
        p = self.hyps[h].get("expects", {}).get(obs_id, 0.5)
        return min(P_CLIP[1], max(P_CLIP[0], p))

    def likelihood(self, h: str, m: Measured, value: bool | None = None, c: float | None = None) -> float:
        value = m.result.value if value is None else value
        c = m.c if c is None else c
        if value is None:
            return 1.0
        p = self.expects(h, m.obs_id)
        p_true_measured = c * p + (1 - c) * (1 - p)
        return p_true_measured if value else 1 - p_true_measured

    def posterior(self, measured: list[Measured], uniform: bool = False) -> dict[str, float]:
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

    def log_lr(self, h: str, m: Measured, against: dict[str, float]) -> float:
        """log-likelihood ratio of h vs. the posterior-weighted mix of the other hypotheses."""
        others = {k: v for k, v in against.items() if k != h}
        z = sum(others.values()) or 1.0
        mix = sum(v / z * self.likelihood(k, m) for k, v in others.items())
        return math.log(self.likelihood(h, m) / mix) if mix > 0 else 0.0

    # ---------------------------------------------------------------- planning
    def obs_for_sources(self, sources: set[str]) -> list[str]:
        return [o for o, d in self.obs_defs.items() if set(d["sources"]) <= sources]

    def expected_info_gain(self, current: dict[str, float], measured: list[Measured], new_obs: list[str], source: str) -> float:
        if not new_obs:
            return 0.0
        c0 = min(0.95, 0.5 + 0.4 * self.ds.sources[source].reliability) if source in self.ds.sources else 0.5
        h0 = entropy(current)
        if len(new_obs) > 8:  # too many outcomes to enumerate -> Monte Carlo estimate
            return self._eig_sampled(current, new_obs, c0, h0)
        exp_h = 0.0
        for outcome in itertools.product([True, False], repeat=len(new_obs)):
            # P(outcome) and posterior after outcome
            joint = {}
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

    def _eig_sampled(self, current: dict[str, float], new_obs: list[str], c0: float, h0: float, n: int = 150) -> float:
        import numpy as np

        rng = np.random.default_rng(0)
        hs = list(current)
        prior = np.array([current[h] for h in hs])
        # P(obs true | h) under measurement noise, shape (H, O)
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
        from .house import critique  # local import to avoid cycle

        available = set(self.case.get("initial_sources", [])) & set(self.ds.sources)
        all_sources = {s for d in self.obs_defs.values() for s in d["sources"]} & set(self.ds.sources)
        rounds: list[Round] = []
        done_obs: list[str] = []
        added: str | None = None
        while True:
            new = [o for o in self.obs_for_sources(available) if o not in done_obs]
            for o in new:
                self.measure(o)
            done_obs += new
            measured = [self._cache[o] for o in done_obs]
            post = self.posterior(measured)
            post_u = self.posterior(measured, uniform=True)
            remaining = sorted(all_sources - available)
            eig = {}
            for s in remaining:
                cand = [o for o in self.obs_for_sources(available | {s}) if o not in done_obs]
                eig[s] = round(self.expected_info_gain(post, measured, cand, s), 4)
            nxt = max(eig, key=eig.get) if eig else None
            crit = critique(self, post, post_u, measured, available, eig)
            rounds.append(Round(len(rounds), sorted(available), added, new, post, post_u, crit, eig, nxt))
            if nxt is None:
                break
            available.add(nxt)
            added = nxt
        return Investigation(self.ds.case, self.case, self.ctx, dict(self._cache), rounds)


def investigate(ds: Dataset) -> Investigation:
    return Engine(ds).run()

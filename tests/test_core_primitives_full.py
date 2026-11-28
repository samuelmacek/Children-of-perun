@@
     res_vs = pr.metric_in_windows(
         ctx, "tbl", "time", "val", op=">", threshold=0, mode="vs_control", scope=scope
     )
     # With empty control (because df and ctrl share same index after scope), x becomes nan -> value False
-    assert res_vs.value is False
+    assert res_vs.value is None
     assert np.isnan(res_vs.details["x"])

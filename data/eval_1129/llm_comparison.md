## engine
```
                     n   top1  diag_ok  diag_wrong  undet
cisco_telemetry    5.0  0.800    0.200       0.000  0.800
optical           27.0  0.852    0.704       0.000  0.296
optical_soft      25.0  1.000    1.000       0.000  0.000
telecomts        109.0  0.587    0.294       0.028  0.679
ALL (micro)      166.0  0.699    0.464       0.018  0.518
ALL (macro)      166.0  0.810    0.549       0.007  0.444
```

## first_impression
```
                     n   top1  errors
cisco_telemetry    5.0  0.800     0.0
optical           27.0  0.926     0.0
optical_soft      25.0  1.000     0.0
telecomts        109.0  0.321     0.0
ALL (micro)      166.0  0.536     0.0
ALL (macro)      166.0  0.762     0.0
```

## perun
```
                     n   top1  errors
cisco_telemetry    5.0  0.200     0.0
optical           27.0  0.333     0.0
optical_soft      25.0  0.560     0.0
telecomts        109.0  0.037     0.0
ALL (micro)      166.0  0.169     0.0
ALL (macro)      166.0  0.283     0.0
```

## engine_on_perun_cases
```
                     n   top1  diag_ok  diag_wrong  undet
cisco_telemetry    5.0  0.800    0.200       0.000  0.800
optical           27.0  0.852    0.704       0.000  0.296
optical_soft      25.0  1.000    1.000       0.000  0.000
telecomts        109.0  0.587    0.294       0.028  0.679
ALL (micro)      166.0  0.699    0.464       0.018  0.518
ALL (macro)      166.0  0.810    0.549       0.007  0.444
```

## claude
```
                    n   top1  errors
cisco_telemetry   5.0  1.000     0.0
optical           9.0  0.778     0.0
optical_soft     18.0  1.000     0.0
telecomts        38.0  0.263     0.0
ALL (micro)      70.0  0.571     0.0
ALL (macro)      70.0  0.760     0.0
```

## engine_on_claude_cases
```
                    n   top1  diag_ok  diag_wrong  undet
cisco_telemetry   5.0  0.800    0.200       0.000  0.800
optical           9.0  0.778    0.778       0.000  0.222
optical_soft     18.0  1.000    1.000       0.000  0.000
telecomts        38.0  0.474    0.211       0.026  0.763
ALL (micro)      70.0  0.671    0.486       0.014  0.500
ALL (macro)      70.0  0.763    0.547       0.007  0.446
```

## perun_on_claude_cases
```
                    n   top1  errors
cisco_telemetry   5.0  0.200     0.0
optical           9.0  0.444     0.0
optical_soft     18.0  0.389     0.0
telecomts        38.0  0.000     0.0
ALL (micro)      70.0  0.171     0.0
ALL (macro)      70.0  0.258     0.0
```


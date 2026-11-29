# Blind cases (labels removed). Answer each with one candidate id.


=== CASE 000 id=telco-opts-0104 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.662 dB, Q-Factor 12.0 dB, A2_Pin -29.7 dBm, BER 2.4816e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-29.7
model_qot_p_5,0.006785714285714286
model_optical_power_p_0,0.0
model_optical_power_p_2,0.8450934433086588
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 001 id=telco-5g-0606 domain=telecomts ===
PROBLEM: The device observed consistently poor downlink signal strength with RSRP spanning -124.6 dB to -122.7 dB. The average RSRP was -123.9 dB. Uplink and downlink MCS values remained at 0.0 throughout the trace, indicating no adaptive modulation coding was used. Downlink block error rate varied between 0.0013 and 0.019 (mean 0.0087), while uplink BLER ranged from 0.0012 to 0.099 with a mean of 0.017.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,15.855483
model_rf_phy_p_8,0.006500000000000001
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.05663275613275614
prbs_ul_current_mean,0.015667
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 002 id=telco-5g-0929 domain=telecomts ===
PROBLEM: Overall the trace shows a period of weaker radio conditions followed by recovery with corresponding shifts in throughput and uplink buffering. RSRP fell to a nadir of −130.79 dB (range −130.9 to −116.0 dB). The average RSRP was −122.1 dB. UL_SNR mirrored this behavior, dropping to as low as 5.63 dB and peaking at 20.68 dB (range 5.2 to 23.1 dB); mean UL_SNR was 14.1 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,230.043185
model_rf_phy_p_8,0.11632142857142856
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.03273809523809524
prbs_ul_current_mean,1.388906
model_mac_sched_p_9,0.024166666666666666

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 003 id=telco-cisco-0025 domain=cisco_telemetry ===
PROBLEM: Cisco IOS-XR streaming telemetry window across 15 routers (180s): BGP neighbor drop=64.0, active route drop=153.0, carrier transitions delta=0.0, output drops delta=1609958.0.

## summary (Routing control plane (BGP, routes), 12 rows)
kpi,mean
model_routing_p_0,1.0
model_interfaces_p_2,0.10582828282828283
input_drops_delta,36.0
model_interfaces_p_1,0.23179957589709918
deleted_routes_max,153.0
model_routing_p_2,0.0

Candidates:
- bgp_session_clear: Bgp session clear
- normal_operation: Normal operation
- port_flap: Port flap
- unknown: Unknown root cause


=== CASE 004 id=telco-opt-0350 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (110 samples across 6 entities, 58s span). Observed: min OSNR 18.2 dB, max BER 0.000152, min input power -29.1 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,0.000152
input_power_min,-29.1
output_power_min,0.4
model_qot_p_0,0.0
model_optical_power_p_2,0.9232193762396302
osnr_zero_count,0.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 005 id=telco-opt-0257 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (25 samples across 6 entities, 13s span). Observed: min OSNR 0.0 dB, max BER 2.03e-08, min input power -38.0 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,2.03e-08
input_power_min,-38.0
output_power_min,0.4
model_qot_p_0,0.0
model_optical_power_p_2,0.002
osnr_zero_count,3.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 006 id=telco-opts-0185 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 22.982 dB, Q-Factor 13.0 dB, A2_Pin -23.7 dBm, BER 6.4224e-07.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-23.7
model_qot_p_5,0.0
model_optical_power_p_0,0.9811037371134022
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 007 id=telco-5g-1750 domain=telecomts ===
PROBLEM: The radio link shows a consistently weak downlink RSRP at -105.0 dB. DL MCS is steady at 7.0 with zero DL BLER, indicating conservative downlink modulation with no observed block errors. UL MCS fluctuates between 14.0 and 16.0; its mean is 14.8. UL BLER varies from 0.049 to 0.15 and averages 0.10, indicating occasional uplink retransmissions. Uplink SNR ranges from 17.7 dB to 21.4 dB with a mean of 19.4 dB, supporting the observed UL MCS levels.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,164.945312
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,1.073984
model_mac_sched_p_9,1.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 008 id=telco-5g-0932 domain=telecomts ===
PROBLEM: RSRP was very stable and low, ranging between -118.0 dB and -116.0 dB. The average RSRP was -116.0 dB. Uplink radio conditions were generally good: UL_SNR varied from 17.7 dB to 22.7 dB with a mean of 19.5 dB, and UL_MCS stayed high between 15.0 and 17.0 (mean 16.9). Downlink MCS was fixed at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,309.754057
model_rf_phy_p_8,0.033190476190476194
model_rf_phy_p_11,0.0360952380952381
model_mac_sched_p_5,0.05493506493506493
prbs_ul_current_mean,1.230312
model_mac_sched_p_9,0.0278531746031746

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 009 id=telco-5g-2354 domain=telecomts ===
PROBLEM: The link experienced periods of weakened downlink signal: RSRP fell by 27 dB to a minimum of -135 dB, with values ranging between -135.0 dB and -108.0 dB. The average RSRP was -114.4 dB. Uplink modulation and coding showed significant drops: UL_MCS reached lows near 0 (range 0 to 18) with a mean of 10.3, while DL_MCS also fell to about 0.12 (range 0.12 to 7) and averaged 5.2.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,169.453125
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.06673809523809524
prbs_ul_current_mean,1.793828
model_mac_sched_p_9,0.08942857142857143

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 010 id=telco-opts-0141 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.512 dB, Q-Factor 11.0 dB, A2_Pin -27.9 dBm, BER 5.0934e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,1.0
a2_pin_mean,-27.9
model_qot_p_5,0.0
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 011 id=telco-5g-0713 domain=telecomts ===
PROBLEM: Over the trace, the downlink reference signal received power weakened notably, falling by about 14 dB to a low near -125.9 dB between t≈50–76. Overall RSRP ranged from -126.1 dB to -112.0 dB. The average RSRP was -119.5 dB. Uplink modulation and coding performance degraded sharply in the same interval: UL MCS dropped to 0 (a decline of 9 points) with observed UL_MCS values spanning 0 to 9 and an average of 4.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.02837301587301587
prbs_ul_current_mean,0.049099
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 012 id=telco-opts-0084 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.824 dB, Q-Factor 11.0 dB, A2_Pin -24.8 dBm, BER 4.6454e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-24.8
model_qot_p_5,0.0
model_optical_power_p_0,0.039856802840732494
model_optical_power_p_2,0.016388704665670436
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 013 id=telco-opt-0239 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (20 samples across 6 entities, 9s span). Observed: min OSNR 0.0 dB, max BER 5.45e-05, min input power -28.0 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,5.45e-05
input_power_min,-28.0
output_power_min,0.4
model_qot_p_0,0.013000000000000001
model_optical_power_p_2,0.03608479532163743
osnr_zero_count,2.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 014 id=telco-opts-0143 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.46 dB, Q-Factor 11.0 dB, A2_Pin -27.9 dBm, BER 5.346e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,1.0
a2_pin_mean,-27.9
model_qot_p_5,0.0
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 015 id=telco-opts-0192 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 22.95 dB, Q-Factor 13.0 dB, A2_Pin -23.7 dBm, BER 6.5824e-07.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-23.7
model_qot_p_5,0.0
model_optical_power_p_0,0.9498568028407324
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 016 id=telco-5g-0864 domain=telecomts ===
PROBLEM: Radio conditions showed a step improvement mid-trace: RSRP rose by 17.63 dB to a peak of -117.00 dB, with values spanning -134.6 dB to -117.0 dB. The RSRP mean was -123.0 dB. Uplink modulation and link quality improved in the same interval: UL_MCS increased by 8 to a maximum of 15 (range 7.0 to 15.0) with a mean of 12.4, and UL_SNR jumped by 16 dB to 20.55 dB (range 4.6 dB to 21.8 dB), mean 14.9 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,374.994536
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,1.072396
model_mac_sched_p_9,0.010396825396825397

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 017 id=telco-opts-0142 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.5 dB, Q-Factor 11.0 dB, A2_Pin -27.9 dBm, BER 5.1512e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,1.0
a2_pin_mean,-27.9
model_qot_p_5,0.0
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 018 id=telco-5g-0699 domain=telecomts ===
PROBLEM: The cell exhibits consistently poor downlink signal strength with RSRP ranging from -115.2 dB to -112.0 dB; the average RSRP is -113.0 dB. Uplink radio conditions are comparatively strong: UL_SNR spans 13.5 dB to 23.5 dB with a mean of 20.3 dB. Modulation and coding on the uplink varies from 9.0 to 13.5 (mean 9.4), while the downlink MCS is fixed at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,6.375
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.016535714285714286
prbs_ul_current_mean,0.262734
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 019 id=telco-5g-0704 domain=telecomts ===
PROBLEM: Cellular link quality is steady with RSRP holding at -112.0 dB and fixed modulation settings of UL MCS 9.0 and DL MCS 6.0. Uplink radio conditions are relatively strong: UL SNR ranged from 15.1 dB to 24.7 dB. The mean UL SNR was 21.6 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,28.120698
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.00392156862745098
model_mac_sched_p_5,0.025295454545454545
prbs_ul_current_mean,0.028516
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 020 id=telco-5g-2410 domain=telecomts ===
PROBLEM: RSRP showed a clear degradation during the trace, falling about 8.8 dB to a minimum near -126.8 dB. Across the session RSRP ranged between -127.0 dB and -118.0 dB. The average RSRP was -124.1 dB. Uplink radio conditions weakened notably: UL_SNR dropped roughly 17.1 dB to a low around 4.8 dB. UL_SNR spanned from 3.3 dB to 23.4 dB, with a mean of 10.2 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,34.684656
model_rf_phy_p_8,0.34375000000000006
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.04173809523809524
prbs_ul_current_mean,0.860899
model_mac_sched_p_9,0.019761904761904762

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 021 id=telco-5g-0611 domain=telecomts ===
PROBLEM: The radio link is weak and steady: RSRP lies between -125.7 dB and -122.9 dB, with an average of -124.2 dB. Uplink modulation is almost unused — UL_MCS ranges from 0 to 2 with a mean near 0.04, while DL_MCS remains fixed at 0.0. Downlink BLER is low and stable, spanning 0.0051 to 0.042 with a mean of 0.022.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,83.43254
model_rf_phy_p_8,0.005928571428571429
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.01969047619047619
prbs_ul_current_mean,0.026308
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 022 id=telco-cisco-0035 domain=cisco_telemetry ===
PROBLEM: Cisco IOS-XR streaming telemetry window across 15 routers (120s): BGP neighbor drop=2.0, active route drop=1.0, carrier transitions delta=0.0, output drops delta=25159973.0.

## summary (Routing control plane (BGP, routes), 12 rows)
kpi,mean
model_routing_p_0,0.1280425962925963
model_interfaces_p_2,0.0
input_drops_delta,24.0
model_interfaces_p_1,0.7052426912612672
deleted_routes_max,0.0
model_routing_p_2,0.4747275469628412

Candidates:
- bgp_session_clear: Bgp session clear
- normal_operation: Normal operation
- port_flap: Port flap
- unknown: Unknown root cause


=== CASE 023 id=telco-5g-2375 domain=telecomts ===
PROBLEM: RSRP was consistently low, staying between -120.0 dB and -114.0 dB. The average RSRP over the session was -117.5 dB. UL SNR varied from 15.9 dB up to 27.4 dB, with a mean of 20.1 dB. Uplink modulation and scheduling showed volatility: UL MCS ranged from 0 to 18 with a mean of 13.1; it experienced a pronounced drop to 0 between t≈60–84.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,197.648438
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,2.746641
model_mac_sched_p_9,0.0025

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 024 id=telco-opts-0162 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 20.634 dB, Q-Factor 12.0 dB, A2_Pin -25.7 dBm, BER 9.9074e-06.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-25.7
model_qot_p_5,1.0
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 025 id=telco-opt-0260 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (18 samples across 6 entities, 7s span). Observed: min OSNR 0.0 dB, max BER 2.07e-08, min input power -38.0 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,2.07e-08
input_power_min,-38.0
output_power_min,0.4
model_qot_p_0,0.0
model_optical_power_p_2,0.0
osnr_zero_count,2.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 026 id=telco-5g-0663 domain=telecomts ===
PROBLEM: RSRP weakened notably during the window, falling by about 14.6 dB to a minimum near –126.6 dBm; overall RSRP ranged from –126.6 dBm to –112.0 dBm. The mean RSRP was approximately –113.5 dBm. Uplink MCS stayed fixed at 9.0 and downlink MCS remained fixed at 7.0. Downlink BLER experienced a spike up to 0.17 (range 0.00 to 0.17) with a mean of 0.014, while uplink BLER stayed at 0.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,0.026953
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 027 id=telco-5g-2424 domain=telecomts ===
PROBLEM: Signal strength showed a noticeable improvement during the interval, with RSRP rising by 7.22 dB to a peak of -117.0 dB; overall RSRP ranged from -124.2 dB to -117.0 dB. The average RSRP was -119.0 dB. Uplink radio conditions were relatively good: UL_SNR varied between 15.6 dB and 23.4 dB with a mean of 19.8 dB, and UL_MCS spanned 13.0 to 17.0 with a mean of 14.8. Downlink MCS stayed constant at 7.0, and DL BLER remained at 0.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,58.601562
model_rf_phy_p_8,0.025809523809523807
model_rf_phy_p_11,0.01
model_mac_sched_p_5,0.01633333333333333
prbs_ul_current_mean,0.840547
model_mac_sched_p_9,0.03

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 028 id=telco-5g-2404 domain=telecomts ===
PROBLEM: RSRP was stable and low, varying between -118.0 dB and -117.0 dB. The mean RSRP was -117.5 dB. UL_SNR stayed healthy, ranging from 17.8 dB to 23.1 dB with a mean of 20.5 dB. UL_MCS fell at one point from 18 to 11 between t=18 and t=43; overall UL_MCS ranged from 11.0 to 18.0 with a mean of 14.5. DL_MCS remained constant at 7.0. DL_BLER was negligible, between 0 and 0.0058 with a mean of 0.0008.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,60.039062
model_rf_phy_p_8,0.09121536796536796
model_rf_phy_p_11,0.11314502164502166
model_mac_sched_p_5,0.2915598845598846
prbs_ul_current_mean,0.883609
model_mac_sched_p_9,0.01226190476190476

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 029 id=telco-5g-0890 domain=telecomts ===
PROBLEM: RSRP was low and stable, ranging between -122.2 dB and -116.4 dB. The mean RSRP was -119.1 dB. Uplink modulation order (UL_MCS) was moderate, between 14.0 and 16.0 with a mean of 14.8. Downlink MCS remained fixed at 7.0. Downlink BLER was very low, ranging from 3.4e-05 to 0.0034 and averaging 0.0012. Uplink BLER was higher, between 0.057 and 0.17 with a mean of 0.12. Uplink SNR sat in a healthy range from 15.5 dB to 20.6 dB, mean 17.9 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,278.125
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.005333333333333333
model_mac_sched_p_5,0.01563095238095238
prbs_ul_current_mean,1.31375
model_mac_sched_p_9,0.032595238095238094

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 030 id=telco-5g-0789 domain=telecomts ===
PROBLEM: The radio link shows consistently weak RSRP around -114 to -113 dB, with an average near -113 dB. Uplink link quality (UL_SNR) remained relatively healthy between 17.1 and 23.0 dB, averaging 20.2 dB. Uplink MCS varied mildly from 15.0 to 18.0 with a mean of 16.5, while downlink MCS stayed constant at 7.0. Downlink error rates were negligible: DL_BLER ranged from 0 to 0.0052 with a mean of 0.00055.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,107.227878
model_rf_phy_p_8,0.07820346320346322
model_rf_phy_p_11,0.10925216450216452
model_mac_sched_p_5,0.0
prbs_ul_current_mean,0.623754
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 031 id=telco-5g-0715 domain=telecomts ===
PROBLEM: RSRP improved notably during the trace, peaking at −112.0 dB after a jump of 13.77 dB; overall RSRP ranged between −127.4 dB and −112.0 dB. The mean RSRP was −124.3 dB. Uplink and downlink modulation and coding remained low but showed discrete uplifts: UL_MCS reached 9 (range 0 to 9) with a mean of 1.0, and DL_MCS reached 6 (range 0 to 6) with a mean of 0.61.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.02316666666666667
prbs_ul_current_mean,0.059741
model_mac_sched_p_9,0.0011111111111111111

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 032 id=telco-opt-0346 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (115 samples across 6 entities, 61s span). Observed: min OSNR 18.2 dB, max BER 0.000154, min input power -29.1 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,0.000154
input_power_min,-29.1
output_power_min,0.4
model_qot_p_0,0.008055555555555555
model_optical_power_p_2,0.9743204251538193
osnr_zero_count,0.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 033 id=telco-5g-2412 domain=telecomts ===
PROBLEM: RSRP showed multiple abrupt changes including at least six notable jumps and drops; the overall RSRP values spanned from -134.2 dB to -121.4 dB. The average RSRP over the trace was -126.6 dB. Uplink modulation (UL_MCS) varied between 10.0 and 16.0 with a mean of 13.7, while downlink modulation (DL_MCS) stayed tighter between 6.0 and 7.0 with a mean of 6.6. Downlink BLER remained very low, ranging from 0 to 0.02 with a mean of 0.0021.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,25.241262
model_rf_phy_p_8,0.01
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.04148015873015873
prbs_ul_current_mean,0.890938
model_mac_sched_p_9,0.07524963924963926

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 034 id=telco-opts-0122 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 16.972 dB, Q-Factor 10.0 dB, A2_Pin -30.8 dBm, BER 0.000896.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-30.8
model_qot_p_5,0.0
model_optical_power_p_0,0.06441666666666668
model_optical_power_p_2,0.10945288723352817
model_qot_p_3,1.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 035 id=telco-5g-2052 domain=telecomts ===
PROBLEM: RSRP remained steady at -104.0 dB throughout the trace. Uplink radio conditions were generally good: UL_SNR varied between 17.7 dB and 23.2 dB, with a mean of 19.3 dB. UL_MCS fluctuated from 14.0 to 17.0, averaging 16.1, while DL_MCS was constant at 7.0. Downlink BLER was 0.0% and uplink BLER ranged from 0.042 to 0.18 with a mean of 0.091.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,186.4375
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,1.375625
model_mac_sched_p_9,0.99

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 036 id=telco-opts-0121 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 16.974 dB, Q-Factor 10.0 dB, A2_Pin -30.8 dBm, BER 0.000879.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-30.8
model_qot_p_5,0.0
model_optical_power_p_0,0.06441666666666668
model_optical_power_p_2,0.13303190484712027
model_qot_p_3,1.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 037 id=telco-5g-0701 domain=telecomts ===
PROBLEM: The link shows a consistently weak downlink reference signal with RSRP steady at -112.0 dB while radio link adaptation is stable: UL MCS locked at 9.0 and DL MCS at 6.0. Downlink block error rate (DL_BLER) declines over the first ~8 seconds (indices 0–80) at an average rate of 0.017 per second; DL_BLER ranged between 0.034 and 0.17. The mean DL_BLER is 0.092. Uplink BLER remained negligible, ranging from 0 to 0.0029 with a mean of 0.00016.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,12.701022
model_rf_phy_p_8,0.0125
model_rf_phy_p_11,0.0063025210084033615
model_mac_sched_p_5,0.0788611111111111
prbs_ul_current_mean,0.027344
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 038 id=telco-opt-0241 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (21 samples across 6 entities, 13s span). Observed: min OSNR 0.0 dB, max BER 4.74e-07, min input power -38.0 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,4.74e-07
input_power_min,-38.0
output_power_min,0.4
model_qot_p_0,0.04627994227994228
model_optical_power_p_2,0.0
osnr_zero_count,1.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 039 id=telco-opts-0123 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 16.984 dB, Q-Factor 10.0 dB, A2_Pin -30.8 dBm, BER 0.000897.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-30.8
model_qot_p_5,0.0
model_optical_power_p_0,0.06441666666666668
model_optical_power_p_2,0.10945288723352817
model_qot_p_3,0.99

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 040 id=telco-opts-0102 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.678 dB, Q-Factor 12.0 dB, A2_Pin -29.7 dBm, BER 2.54e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-29.7
model_qot_p_5,0.0025
model_optical_power_p_0,0.0
model_optical_power_p_2,0.8450934433086588
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 041 id=telco-cisco-0037 domain=cisco_telemetry ===
PROBLEM: Cisco IOS-XR streaming telemetry window across 15 routers (120s): BGP neighbor drop=2.0, active route drop=1.0, carrier transitions delta=0.0, output drops delta=17217394.0.

## summary (Routing control plane (BGP, routes), 12 rows)
kpi,mean
model_routing_p_0,0.08750108225108226
model_interfaces_p_2,0.0
input_drops_delta,24.0
model_interfaces_p_1,0.7328260245946003
deleted_routes_max,1.0
model_routing_p_2,0.6639233511586454

Candidates:
- bgp_session_clear: Bgp session clear
- normal_operation: Normal operation
- port_flap: Port flap
- unknown: Unknown root cause


=== CASE 042 id=telco-cisco-0023 domain=cisco_telemetry ===
PROBLEM: Cisco IOS-XR streaming telemetry window across 15 routers (120s): BGP neighbor drop=0.0, active route drop=0.0, carrier transitions delta=0.0, output drops delta=719786.0.

## summary (Routing control plane (BGP, routes), 12 rows)
kpi,mean
model_routing_p_0,0.048988555132517986
model_interfaces_p_2,0.0
input_drops_delta,24.0
model_interfaces_p_1,0.645348030366606
deleted_routes_max,0.0
model_routing_p_2,0.05742380903410315

Candidates:
- bgp_session_clear: Bgp session clear
- normal_operation: Normal operation
- port_flap: Port flap
- unknown: Unknown root cause


=== CASE 043 id=telco-opts-0184 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 22.946 dB, Q-Factor 13.0 dB, A2_Pin -23.7 dBm, BER 6.848e-07.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-23.7
model_qot_p_5,0.0
model_optical_power_p_0,0.9811037371134022
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 044 id=telco-5g-0646 domain=telecomts ===
PROBLEM: Cell radio conditions weakened over the capture: RSRP fell by 8.54 dB to a low near -120.54 dB (observed range -120.5 dB to -112.0 dB). The average RSRP was -114.9 dB. Uplink SNR remained healthy with values between 12.2 dB and 24.3 dB and a mean of 19.3 dB. Uplink transport activity showed intermittent large bursts. UL_MCS spiked up to 17 (range 9.0–17.0, mean 9.7), and UL_NPRB briefly reached 36.66 (range 5.0–36.7, mean 6.5).

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.06188311688311688
prbs_ul_current_mean,0.227109
model_mac_sched_p_9,0.022424242424242423

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 045 id=telco-5g-0647 domain=telecomts ===
PROBLEM: Overall the trace shows a generally weak downlink radio environment with intermittent uplink capacity bursts and light traffic. RSRP declined by about 8.5 dB to a minimum near -120.5 dBm (observed low) and varied between -120.5 dBm and -112.0 dBm. The average RSRP was -116.6 dBm.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,5.204067
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.05732756132756132
prbs_ul_current_mean,0.228672
model_mac_sched_p_9,0.03375757575757576

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 046 id=telco-5g-2393 domain=telecomts ===
PROBLEM: The radio link shows consistently weak downlink signal strength with RSRP between -118.0 dB and -117.0 dB; the average RSRP is -117.6 dB. Uplink radio conditions are good: UL_SNR ranges from 18.0 dB to 22.7 dB with a mean of 20.5 dB, and UL_MCS is high, ranging 13.8–15.0 with a mean of 14.9. Downlink MCS is fixed at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,58.679688
model_rf_phy_p_8,0.18763034188034183
model_rf_phy_p_11,0.044083333333333335
model_mac_sched_p_5,0.0
prbs_ul_current_mean,0.879716
model_mac_sched_p_9,0.013333333333333334

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 047 id=telco-5g-0930 domain=telecomts ===
PROBLEM: RSRP showed notable variation during the trace, falling to a minimum of -130.9 dB and rising to a maximum of -116.0 dB. The average RSRP was -122.1 dB, with the weakest values occurring early and stronger values later in the capture. UL_MCS remained high overall, ranging from 15.0 to 17.0 with a mean of 16.7, while DL_MCS stayed constant at 7.0. Downlink BLER was very low, between 0 and 0.0051 (mean 0.0011).

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,234.261935
model_rf_phy_p_8,0.08548809523809522
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,1.219063
model_mac_sched_p_9,0.028095238095238093

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 048 id=telco-opts-0160 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 20.638 dB, Q-Factor 12.0 dB, A2_Pin -25.7 dBm, BER 9.7188e-06.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-25.7
model_qot_p_5,0.9684047619047618
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 049 id=telco-5g-2411 domain=telecomts ===
PROBLEM: RSRP experienced multiple abrupt changes, including at least four significant jumps/drops with the largest fall reaching -134.0 dB; RSRP values ranged between -134.0 dB and -121.6 dB. The mean RSRP was -126.6 dB. Uplink modulation (UL_MCS) varied between 10.0 and 16.0 with a mean of 14.1. Downlink modulation (DL_MCS) stayed low, ranging from 6.0 to 7.0 with a mean of 6.8.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,25.125294
model_rf_phy_p_8,0.01125
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.04431746031746032
prbs_ul_current_mean,0.876016
model_mac_sched_p_9,0.0894163059163059

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 050 id=telco-opt-0217 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (18 samples across 6 entities, 9s span). Observed: min OSNR 17.3 dB, max BER 0.000348, min input power -30.1 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,0.000348
input_power_min,-30.1
output_power_min,0.4
model_qot_p_0,0.40977417027417024
model_optical_power_p_2,0.3634200955586317
osnr_zero_count,0.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 051 id=telco-5g-0897 domain=telecomts ===
PROBLEM: RSRP improved notably mid-window, rising by 10.15 dB to a peak of −117.00 dB between t≈32 and t≈53. Overall RSRP ranged from −127.3 dB to −117.0 dB. The average RSRP was −119.4 dB. Uplink radio conditions were strong: UL_SNR spanned 12.2 dB to 21.4 dB with a mean of 17.7 dB. UL_MCS stayed high between 14.0 and 15.0 (mean 14.9). Downlink MCS was steady at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,288.617188
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.013857142857142854
prbs_ul_current_mean,1.313906
model_mac_sched_p_9,0.04225

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 052 id=telco-5g-0275 domain=telecomts ===
PROBLEM: The cell reports moderately strong and stable downlink signal strength with RSRP ranging from -82.0 dB to -76.0 dB. The mean RSRP is -80.9 dB. Uplink radio conditions are good: UL_SNR spans 15.3 dB to 23.8 dB with a mean of 21.6 dB. Uplink modulation coding shows limited variation; UL_MCS ranges from 9.0 to 11.5 with a mean of 9.1, while DL_MCS is fixed at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,12.289062
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.010909090909090908
prbs_ul_current_mean,0.104922
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 053 id=telco-cisco-0015 domain=cisco_telemetry ===
PROBLEM: Cisco IOS-XR streaming telemetry window across 14 routers (110s): BGP neighbor drop=0.0, active route drop=0.0, carrier transitions delta=0.0, output drops delta=17555796.0.

## summary (Routing control plane (BGP, routes), 12 rows)
kpi,mean
model_routing_p_0,0.048988555132517986
model_interfaces_p_2,0.0
input_drops_delta,22.0
model_interfaces_p_1,0.9630051510237269
deleted_routes_max,0.0
model_routing_p_2,0.05742380903410315

Candidates:
- bgp_session_clear: Bgp session clear
- normal_operation: Normal operation
- port_flap: Port flap
- unknown: Unknown root cause


=== CASE 054 id=telco-5g-0668 domain=telecomts ===
PROBLEM: The radio link shows a brief improvement in measured downlink power early in the trace: RSRP increased to a peak of -112.0 dB, with observed values ranging between -126.1 dB and -112.0 dB. The mean RSRP over the period is -112.2 dB. Uplink link quality demonstrates transient gains: UL_SNR rose to as high as 23.18 dB, with UL_SNR spanning 9.7 dB to 24.3 dB and averaging 21.2 dB.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0014285714285714286
model_mac_sched_p_5,0.0
prbs_ul_current_mean,0.183984
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 055 id=telco-opt-0335 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (113 samples across 6 entities, 64s span). Observed: min OSNR 24.8 dB, max BER 2.63e-07, min input power -22.9 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,2.63e-07
input_power_min,-22.9
output_power_min,0.4
model_qot_p_0,0.9893667864883985
model_optical_power_p_2,0.0
osnr_zero_count,0.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 056 id=telco-5g-0093 domain=telecomts ===
PROBLEM: The link shows consistently strong downlink signal strength with RSRP ranging from -76.0 dB to -73.0 dB and a mean of -73.3 dB. Uplink SNR varied between 17.5 dB and 24.2 dB, averaging 20.1 dB. Uplink MCS fluctuated over the capture—reaching lows near 8 and peaking at 18, with an overall mean of 15.4. Downlink MCS remained steady at 7.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,290.945312
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.019166666666666665
prbs_ul_current_mean,1.561094
model_mac_sched_p_9,0.007083333333333333

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 057 id=telco-5g-0609 domain=telecomts ===
PROBLEM: Overall signal conditions were weak but stable: RSRP ranged between -125.5 dB and -122.9 dB. The mean RSRP was -124.2 dB. Uplink channel quality showed variability: UL_SNR spanned -1.8 dB to 11.5 dB, with a mean of 8.5 dB. UL_MCS briefly jumped to 6 between t≈31–46; across the trace UL_MCS ranged from 0 to 6 with a mean of 0.42. Downlink MCS remained at 0.0 throughout.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,104.835662
model_rf_phy_p_8,0.002
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.026833333333333334
prbs_ul_current_mean,0.073332
model_mac_sched_p_9,0.013333333333333332

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 058 id=telco-opts-0161 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 20.648 dB, Q-Factor 12.0 dB, A2_Pin -25.7 dBm, BER 9.8468e-06.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-25.7
model_qot_p_5,0.9750714285714285
model_optical_power_p_0,0.0
model_optical_power_p_2,0.0
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 059 id=telco-opt-0347 domain=optical ===
PROBLEM: Optical transport telemetry window on ARNO-SPO1400-Optical (107 samples across 6 entities, 54s span). Observed: min OSNR 18.2 dB, max BER 0.000152, min input power -29.1 dBm.

## summary (Amplifier / channel optical power, 15 rows)
kpi,mean
ber_max,0.000152
input_power_min,-29.1
output_power_min,0.4
model_qot_p_0,0.0
model_optical_power_p_2,0.904002369436909
osnr_zero_count,0.0

Candidates:
- normal_operation: Normal operation
- optical_hard_failure: Optical hard failure
- optical_soft_failure: Optical soft failure
- unknown: Unknown root cause


=== CASE 060 id=telco-5g-2436 domain=telecomts ===
PROBLEM: RSRP stayed weak and stable, ranging from -121.0 dB to -117.0 dB. The average RSRP was -118.9 dB. UL SNR varied between 16.5 dB and 22.5 dB, with a mean of 19.8 dB. UL MCS fell sharply around t≈38–58 to a minimum of 11 and otherwise reached up to 18; the UL MCS mean was 14.4. DL MCS remained constant at 7.0. UL BLER showed a pronounced spike between t≈33–50, peaking at 0.26; overall UL BLER ranged from 0.044 to 0.26 and averaged 0.11.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,60.617188
model_rf_phy_p_8,0.029130952380952382
model_rf_phy_p_11,0.0575
model_mac_sched_p_5,0.016266233766233765
prbs_ul_current_mean,0.9975
model_mac_sched_p_9,0.03517460317460317

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 061 id=telco-5g-0274 domain=telecomts ===
PROBLEM: The radio link shows relatively stable but moderate downlink signal strength with RSRP ranging from -82.0 dB to -76.0 dB and an average of -79.7 dB. Uplink radio quality is strong: UL_SNR spans 14.1 dB to 23.6 dB with a mean of 21.3 dB. Uplink modulation and resource use are light; UL_MCS varies between 9.0 and 13.6 (mean 9.5), UL_NPRB between 5.0 and 16.1 (mean 5.8), and PRBs_UL_Current between 0 and 6.5 (mean 0.25).

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,13.460938
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.06647619047619047
prbs_ul_current_mean,0.245078
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 062 id=telco-opts-0103 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.692 dB, Q-Factor 12.0 dB, A2_Pin -29.7 dBm, BER 2.5016e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-29.7
model_qot_p_5,0.018119047619047618
model_optical_power_p_0,0.0
model_optical_power_p_2,0.8450934433086588
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 063 id=telco-5g-2075 domain=telecomts ===
PROBLEM: RSRP remained steady at -104.0 dB throughout the observation. Uplink radio conditions were generally strong: UL_SNR ranged from 17.6 dB to 22.1 dB, with a mean of 19.2 dB. UL_MCS varied between 15.0 and 17.0 with an average of 15.8. Downlink MCS was fixed at 7.0 and DL_BLER was consistently 0.0, while UL_BLER ranged from 0.045 to 0.16 with a mean of 0.09.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,187.164062
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,1.311641
model_mac_sched_p_9,0.9925

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 064 id=telco-5g-0648 domain=telecomts ===
PROBLEM: RSRP weakened overall, falling by about 8.5 dB to a low near -120.5 dB; its observed values span -120.5 dB to -112.0 dB. The mean RSRP is -118.3 dB. Uplink MCS showed a notable upward excursion, reaching 17 and ranging between 9.0 and 17.0. The mean UL_MCS is 9.7. Downlink MCS stayed low and stable between 6.0 and 7.0, with a mean of 6.3.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,5.204067
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.05288311688311688
prbs_ul_current_mean,0.230625
model_mac_sched_p_9,0.03486868686868687

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 065 id=telco-5g-2356 domain=telecomts ===
PROBLEM: The radio link weakened mid-trace: RSRP fell to a minimum of -135.0 dB (range -135.0 to -108.0). The mean RSRP was -116.3 dB. Uplink modem performance showed wide modulation variability: UL_MCS ranged from 0.26 to 18 with a mean of 10.3, including a deep dip to ~0.26 and a recovery to 18. Downlink MCS varied between 0.12 and 7 with a mean of 5.6.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,69.4375
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.007357142857142857
prbs_ul_current_mean,1.333594
model_mac_sched_p_9,0.338034632034632

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 066 id=telco-5g-0887 domain=telecomts ===
PROBLEM: Cell radio conditions were consistently weak but stable: RSRP varied between -118.3 dB and -116.4 dB, with an average of -117.1 dB. Uplink link quality was moderate—UL_SNR ranged from 17.7 dB to 20.6 dB and averaged 19.2 dB. Uplink modulation indicated relatively good spectral efficiency, with UL_MCS between 14.0 and 16.0 (mean 14.6), while downlink modulation was fixed at MCS 7.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,292.890625
model_rf_phy_p_8,0.04644780219780219
model_rf_phy_p_11,0.08325396825396826
model_mac_sched_p_5,0.013468253968253968
prbs_ul_current_mean,1.327969
model_mac_sched_p_9,0.01881746031746032

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 067 id=telco-5g-0665 domain=telecomts ===
PROBLEM: RSRP showed notable variation: it fell to a minimum of -126.56 dB and rose to a maximum of -112.00 dB. The average RSRP was -117.2 dB. UL_MCS remained fixed at 9.0 while DL_MCS stayed fixed at 7.0. DL BLER ranged from 0.00 to 0.17 with a mean of 0.047; overall it trended downward over a ~7.3 s window (indices 54–127) with an average decrease of ~0.022 per second, though a brief spike reached 0.17. UL BLER remained at 0.0.

## summary (MAC scheduler (MCS, PRB), 84 rows)
kpi,mean
dl_numberofpackets_mean,0.0
model_rf_phy_p_8,0.0
model_rf_phy_p_11,0.0
model_mac_sched_p_5,0.0
prbs_ul_current_mean,0.027734
model_mac_sched_p_9,0.0

Candidates:
- antenna_failure: Antenna failure
- buffer_overflow: Buffer overflow
- co_channel_interference_mild: Co channel interference mild
- co_channel_interference_severe: Co channel interference severe
- doppler_shift_severe: Doppler shift severe
- faulty_handover: Faulty handover
- faulty_rf_filters: Faulty rf filters
- high_congestion_gradual: High congestion gradual
- high_congestion_spike: High congestion spike
- normal_congestion: Normal congestion
- normal_operation: Normal operation
- resource_allocation_bug: Resource allocation bug
- rf_jamming: Rf jamming
- unknown: Unknown root cause


=== CASE 068 id=telco-opts-0083 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.784 dB, Q-Factor 11.0 dB, A2_Pin -24.8 dBm, BER 4.6036e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-24.8
model_qot_p_5,0.0
model_optical_power_p_0,0.039856802840732494
model_optical_power_p_2,0.016388704665670436
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause


=== CASE 069 id=telco-opts-0085 domain=optical_soft ===
PROBLEM: Optical testbed QoT telemetry window (50 samples): mean OSNR 19.81 dB, Q-Factor 11.0 dB, A2_Pin -24.8 dBm, BER 4.6614e-05.

## summary (Amplifier / channel optical power, 20 rows)
kpi,mean
model_qot_p_4,0.0
a2_pin_mean,-24.8
model_qot_p_5,0.0
model_optical_power_p_0,0.039856802840732494
model_optical_power_p_2,0.016388704665670436
model_qot_p_3,0.0

Candidates:
- normal_operation: Normal operation
- soft_class_1_filter_shift: Soft class 1 filter shift
- soft_class_2_span2_attenuation: Soft class 2 span2 attenuation
- soft_class_3_severe_osnr_ber: Soft class 3 severe osnr ber
- soft_class_4_moderate_ber_deg: Soft class 4 moderate ber deg
- soft_class_5_light_attenuation: Soft class 5 light attenuation
- unknown: Unknown root cause

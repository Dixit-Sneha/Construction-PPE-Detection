# Research Summary & Verified Literature — SiteGuard

SiteGuard contributes a **systems-integration and spatiotemporal engineering architecture** bridging single-stage PPE detectors with real-world multi-camera site deployment constraints. It does **not** claim novel neural architectures or a newly collected training dataset.

---

## 1. Core Technical & Research Highlights

- **Anatomical Keypoint-Guided PPE Association**: Anchors detected `Hardhat`, `Safety Vest`, and `Mask` boxes inside dynamic COCO-17 pose regions rather than raw person boxes ([app/core/ppe_assigner.py](../app/core/ppe_assigner.py)).
- **Hungarian Trajectory Smoothing**: Pairs constant-velocity track predictions globally via `scipy.optimize.linear_sum_assignment` and applies a 15-frame majority vote (`PPEStatusSmoother`), achieving `100.0%` false-alarm reduction (`16 -> 0` frames) in simulated `15%` detection dropout benchmarks ([scripts/benchmark.py](../scripts/benchmark.py)).
- **CPU Runtime Acceleration**: Dual PyTorch / ONNX Runtime backends cut mean PPE inference tail latency (`p95`: `136.13 ms -> 96.07 ms`) and achieve `12.85 FPS` PPE + `12.86 FPS` COCO-17 pose execution on CPU (`CPUExecutionProvider`).
- **Spatial Hazard Rules**: Evaluates normalized ray-casting polygon intrusion (`point_in_polygon`) and expanded machinery/vehicle margins (`0.35`).

For full academic manuscripts, experimental boundaries, and IEEE-formatted sections, see:
- [research/RESEARCH_DOSSIER.md](research/RESEARCH_DOSSIER.md)
- [research/TECHNICAL_WRITING_DOSSIER.md](research/TECHNICAL_WRITING_DOSSIER.md)
- [academic/MAJOR_PROJECT_REPORT.md](academic/MAJOR_PROJECT_REPORT.md)

---

## 2. Verified Peer-Reviewed References

1. Nath, N. D., Behzadan, A. H., & Paal, S. G. (2020). *Deep learning for site safety: Real-time detection of personal protective equipment*. Automation in Construction, 112, 103085. DOI: [10.1016/j.autcon.2020.103085](https://doi.org/10.1016/j.autcon.2020.103085)
2. Wang, Z. et al. (2021). *Fast Personal Protective Equipment Detection for Real Construction Sites Using Deep Learning Approaches*. Sensors, 21(10), 3478. DOI: [10.3390/s21103478](https://doi.org/10.3390/s21103478)
3. Gallo, G. et al. (2022). *A Smart System for Personal Protective Equipment Detection in Industrial Environments Based on Deep Learning at the Edge*. IEEE Access. DOI: [10.1109/ACCESS.2022.3215148](https://doi.org/10.1109/ACCESS.2022.3215148)
4. Redmon, J. et al. (2016). *You Only Look Once: Unified, Real-Time Object Detection*. IEEE CVPR. DOI: [10.1109/CVPR.2016.91](https://doi.org/10.1109/CVPR.2016.91)
5. Bewley, A. et al. (2016). *Simple Online and Realtime Tracking*. IEEE ICIP. DOI: [10.1109/ICIP.2016.7533003](https://doi.org/10.1109/ICIP.2016.7533003)
6. Kuhn, H. W. (1955). *The Hungarian method for the assignment problem*. Naval Research Logistics Quarterly, 2(1–2), 83–97. DOI: [10.1002/nav.3800020109](https://doi.org/10.1002/nav.3800020109)
7. Kim, D. et al. (2019). *Remote proximity monitoring between mobile construction resources using camera-mounted UAVs*. Automation in Construction, 99, 168–182. DOI: [10.1016/j.autcon.2018.12.014](https://doi.org/10.1016/j.autcon.2018.12.014)
8. Luo, X. et al. (2019). *Vision-based detection and visualization of dynamic workspaces*. Automation in Construction, 104, 1–13. DOI: [10.1016/j.autcon.2019.04.001](https://doi.org/10.1016/j.autcon.2019.04.001)
9. Cheng, J. et al. (2022). *Automation in Construction*, 139, 104312. DOI: [10.1016/j.autcon.2022.104312](https://doi.org/10.1016/j.autcon.2022.104312)
10. Biryukov, A. et al. (2021). *Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*. IETF RFC 9106. DOI: [10.17487/RFC9106](https://doi.org/10.17487/RFC9106)

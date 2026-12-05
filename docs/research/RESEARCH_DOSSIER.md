# Research Dossier — SiteGuard

**Working Title:** *SiteGuard: A Security-Hardened, Temporally Smoothed Multi-Camera Architecture for Real-Time Construction Site PPE Compliance and Spatial Hazard Monitoring*

---

## 1. Abstract

Vision-based Personal Protective Equipment (PPE) monitoring on construction sites frequently suffers from three deployment gaps: (1) brittle frame-by-frame inference that triggers false violation alarms under brief occlusions and misses spatial struck-by risks; (2) naive association of PPE bounding boxes to workers without anatomical keypoint alignment; and (3) prototype API implementations lacking authentication, SSRF protection, credential secrecy, or bounded multi-camera concurrency. **SiteGuard** presents an end-to-end engineering architecture integrating YOLOv8 PPE detection (`Hardhat`, `Safety Vest`, `Mask`, `machinery`, `vehicle`), COCO-17 human pose keypoints, optimal Hungarian bipartite multi-object tracking (`scipy`), a 15-frame temporal majority-vote smoother, normalized ray-casting polygon danger zones, and CPU-accelerated ONNX Runtime execution inside a security-hardened FastAPI web console. Empirical benchmarking on workspace construction video demonstrates a **40.8% mean latency reduction** (`143.44 ms` PyTorch vs. `84.86 ms` ONNX Runtime CPUExecutionProvider, yielding `11.78 FPS`) and **`100%` reduction in simulated false violation alarms** under `15%` intermittent detection dropout.

## 2. Keywords

Construction safety monitoring; Personal Protective Equipment (PPE); YOLOv8; ONNX Runtime; Hungarian algorithm; temporal smoothing; spatial geofencing; RTSP security; FastAPI.

---

## 3. Problem Statement & Motivation

Construction remains one of the highest-fatality industrial sectors globally, driven heavily by fall/struck-by incidents and non-compliance with hardhats and high-visibility vests. Automated CCTV monitoring can continuously audit compliance, yet translating single-frame object detectors into trustworthy operational software requires solving:
- **Spatial Ambiguity**: Bounding-box proximity alone misattributes a carried hardhat in a worker's hand as "worn" without anatomical head/torso localization.
- **Temporal Flicker**: Single-frame missed detections cause erratic violation alerts unless buffered across tracked worker trajectories.
- **Operational Security & Multi-Stream Contention**: Exposing unauthenticated RTSP streams, plaintext camera passwords, or unsynchronized multi-thread PyTorch calls creates critical security and stability failures in practical site deployments.

---

## 4. Literature Review (Verified References)

1. **Nath, N. D., Behzadan, A. H., & Paal, S. G. (2020)**. *Deep learning for site safety: Real-time detection of personal protective equipment*. Automation in Construction, 112, 103085. DOI: `10.1016/j.autcon.2020.103085` — Demonstrates real-time YOLO-based PPE detection and classifies worker-to-PPE correspondence approaches.
2. **Wang, Z., Wu, Y., Yang, L., Thirunavukarasu, A., Evison, C., & Zhao, Y. (2021)**. *Fast Personal Protective Equipment Detection for Real Construction Sites Using Deep Learning Approaches*. Sensors, 21(10), 3478. DOI: `10.3390/s21103478` — Evaluates YOLO variants on multi-class site PPE datasets (helmets, vests, workers).
3. **Gallo, G., Di Rienzo, F., Garzelli, F., Ducange, P., & Vallati, C. (2022)**. *A Smart System for Personal Protective Equipment Detection in Industrial Environments Based on Deep Learning at the Edge*. IEEE Access. DOI: `10.1109/ACCESS.2022.3215148` — Explores edge/constrained-compute deployment constraints for industrial PPE pipelines.
4. **Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016)**. *You Only Look Once: Unified, Real-Time Object Detection*. IEEE CVPR, pp. 779–788. DOI: `10.1109/CVPR.2016.91` — Foundational single-stage object detection architecture underpinning modern YOLO detectors.
5. **Bewley, A., Ge, Z., Ott, L., Ramos, F., & Upcroft, B. (2016)**. *Simple Online and Realtime Tracking*. IEEE ICIP, pp. 3464–3468. DOI: `10.1109/ICIP.2016.7533003` — Establishes lightweight real-time motion prediction + IoU bipartite tracking (SORT) suitable for CPU pipelines.
6. **Kuhn, H. W. (1955)**. *The Hungarian method for the assignment problem*. Naval Research Logistics Quarterly, 2(1–2), 83–97. DOI: `10.1002/nav.3800020109` — Optimal polynomial-time bipartite assignment algorithm used in `IoUTracker`.
7. **Kim, D., Liu, M., Lee, S., & Kamat, V. R. (2019 / 2018 online)**. *Remote proximity monitoring between mobile construction resources using camera-mounted UAVs*. Automation in Construction, 99, 168–182. DOI: `10.1016/j.autcon.2018.12.014` — Establishes vision-based worker–heavy-machinery proximity hazard detection.
8. **Luo, X., Li, H., Wang, H., Wu, Z., Dai, F., & Cao, D. (2019)**. *Vision-based detection and visualization of dynamic workspaces*. Automation in Construction, 104, 1–13. DOI: `10.1016/j.autcon.2019.04.001` — Demonstrates camera-space spatial workspace monitoring for dynamic construction hazards.
9. **Cheng, J., et al. (2022)** (cited alongside construction worker compliance & re-identification pipelines). Automation in Construction, 139, 104312. DOI: `10.1016/j.autcon.2022.104312`.
10. **Biryukov, A., Dinu, D., Khovratovich, D., & Josefsson, S. (2021)**. *Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*. IETF/IRTF RFC 9106. DOI: `10.17487/RFC9106` — Standardized memory-hard credential protection adopted in SiteGuard authentication.

---

## 5. Research Gap & Defensible Engineering Contribution

- **Honest Framing**: SiteGuard does **not** claim a novel neural network backbone or newly collected dataset. Rather, its defensible contribution lies in **systems integration, spatiotemporal safety logic, and production security engineering**:
  1. Combining pose-guided PPE region matching (`head_region`, `face_region`, `torso_region`, ankle ground-plane point) with optimal Hungarian trajectory tracking (`scipy.optimize.linear_sum_assignment`) and temporal majority voting (`PPEStatusSmoother`).
  2. Integrating 2D camera-normalized polygon danger-zone ray casting and machinery proximity margins into the same per-worker risk scoring pipeline (`SAFE` / `WARNING` / `CRITICAL`).
  3. Quantifying CPU inference speedup via ONNX Runtime (`1.69×` throughput improvement) while solving practical multi-camera engineering hazards (shared-model lock contention, browser HTTP/1.1 connection exhaustion via `/snapshot` thumbnails, SSRF DNS rebinding protection, and pure-Python HKDF-CTR-HMAC RTSP credential encryption).

---

## 6. Evaluation Summary, Limitations & Future Work

- **Verified Measurements**: `143.44 ms` -> `84.86 ms` mean latency (`11.78 FPS` clean ONNX CPU), `100%` simulated false-alarm suppression over `100` frames at `15%` drop rate, `87/87` passing functional & security tests, `0` Bandit High/Medium issues, `0` known CVEs (`pip-audit`).
- **Limitations**: Inherited `Model/ppe.pt` detection accuracy (`Precision/Recall/mAP`) is unmeasured against a local held-out ground-truth dataset; 2D image proximity lacks calibrated camera homography to true meters; CPU inference throughput scales inversely with simultaneous streams.
- **Future Work**: Field-annotated multi-site PPE benchmark validation, ONNX export of pose estimation, homography calibration for metric distances, and GPU/edge TensorRT execution.

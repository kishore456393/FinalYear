# Demo checklist

Use an isolated demo site at schema revision `0015` with a manager account and Windows inference connected. Use generated video files for the walkthrough. Follow the [multi-camera walkthrough](MULTI_CAMERA_DEMO.md) in order.

- [ ] Create a department on Cameras, add a file camera, and verify manager department access.
- [ ] Start four file cameras, check their live counts, then test the waiting queue.
- [ ] Open a full-quality focus stream and close it with the keyboard.
- [ ] Review a fused event, its primary snapshot and supporting camera strip.
- [ ] Save station rectangles and select the camera's department in the employee form. Check identity ambiguity and expiry with the synthetic tests.
- [ ] Stop a camera, check its uncovered range in Reports, filter reports and export the CSV.
- [ ] Stop a department and check that it disappears from Live. Move its stopped cameras and employees with **Move and delete** and confirm old alerts remain in Reports.
- [ ] Repeat navigation in dark mode and at a narrow browser width.

- [ ] On a disposable site with synthetic alerts, cancel **Delete all alerts** once. Then confirm and verify the count across filters and the corresponding report entries.

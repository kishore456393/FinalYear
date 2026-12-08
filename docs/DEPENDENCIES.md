# Dependencies for the multi-camera demo

Inference reuses the pinned Ultralytics, PyTorch, OpenCV and InsightFace installations. The API uses the existing FastAPI, SQLAlchemy and Alembic stack. The web app uses its existing React Query, Radix Dialog, lucide-react and Recharts dependencies.

The inference audit reported 30 advisories for filelock 4.2.4. The inference requirements now pin filelock 4.3.0. The patched environment passed pip check. Auditing the exact API and inference requirements with pip-audit reported zero known vulnerabilities in each. npm audit reported zero vulnerabilities across 171 dependencies. These checks cover the versions and advisory data available at the time of the run.

On 8 December 2026, pip-audit checked the explicit pins in all three Python requirements files with dependency resolution disabled. It reported zero known advisories. npm audit checked the web lockfile and also reported zero. See the [security audit](SECURITY.md#security-audit-of-c79d340) for scope and limitations.

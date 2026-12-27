# Dependencies for the multi-camera demo

Inference reuses the pinned Ultralytics, PyTorch, OpenCV and InsightFace installations. The API uses the existing FastAPI, SQLAlchemy and Alembic stack. The web app uses its existing React Query, Radix Dialog, lucide-react and Recharts dependencies.

The inference audit reported 30 advisories for filelock 4.2.4. The inference requirements now pin filelock 4.3.0. The patched environment passed pip check. Auditing the exact API and inference requirements with pip-audit reported zero known vulnerabilities in each. npm audit reported zero vulnerabilities across 171 dependencies. These checks cover the versions and advisory data available at the time of the run.

On 8 December 2026, pip-audit checked the explicit pins in all three Python requirements files with dependency resolution disabled. It reported zero known advisories. npm audit checked the web lockfile and also reported zero. See the [security audit](SECURITY.md#security-audit-of-c79d340) for scope and limitations.

## Inference audit follow-up for run 54

[CI run 54](https://github.com/kishore456393/FinalYear/actions/runs/52073857842)
reported [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
for Pillow 13.0.0 after the API and inference tests passed. The advisory concerns
ImageMath arithmetic. The application does not call ImageMath, and the upload
decoder restricts Pillow to JPEG and PNG before format detection. This change
narrows accepted decoder paths. It does not patch Pillow or establish that all
third-party paths are unaffected.

At review time PyPI listed no patched release. Keep monitoring the advisory.
When a compatible fixed version is available, update the inference pin, run
the full dependency audit and rerun the image-format tests and model replay
before deployment.

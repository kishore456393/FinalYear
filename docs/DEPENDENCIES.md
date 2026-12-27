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

## Temporary Pillow source pin after run 55

The inference requirements now use the [maintainers' fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08)
for CVE-2026-137940. Pip checks the SHA-256 of the source archive before
compiling it. The inference test checks the installed version and archive hash
because multiple development snapshots can share version 13.1.0.dev0.
Keep the JPEG and PNG restriction in place.

On Windows x64 install Visual Studio 2022 Build Tools with Desktop development
with C++, the Windows SDK and a standalone [vcpkg checkout](https://learn.microsoft.com/vcpkg/get_started/get-started).
Run bootstrap-vcpkg.bat and add its directory to PATH. Follow step 2 of
the README in PowerShell. For an existing environment skip venv creation
and rerun the install with the two library variables set. Allow time for
compilation. On Ubuntu install build-essential, Python development headers,
libjpeg-dev and zlib1g-dev before installing requirements.

PyPI cannot look up this development version. Supplement the regular audit
with an OSV check of the installed version. Version checks alone cannot
establish the safety of a particular source revision.

```powershell
python -m pip list --format=freeze | Select-String "^pillow==" | Set-Content -Encoding ascii "$env:TEMP\pillow.txt"
pip-audit -s osv --no-deps --disable-pip -r "$env:TEMP\pillow.txt"
```

Switch back to a fixed PyPI wheel as soon as one is released. Remove the
temporary source assertion and native build steps at that point. Rerun the
audits, inference tests and model replay before deployment.

# Vision Monitor

Vision Monitor combines live camera feeds, employee face enrollment, activity alerts, and reports in a manager dashboard.

## First run on Windows

Install Git, Docker Desktop, and Python 3.11. Clone the monitoring branch and open it in PowerShell. See the [eight-feature walkthrough](docs/MONITORING.md) for existing installations.

```powershell
git clone --branch feat/monitoring-and-review https://github.com/kishore456393/FinalYear.git
Set-Location FinalYear
```

1. Create your local configuration. Run these commands from the folder that contains `start.bat`. If you already have a local configuration, keep using it.

   ```powershell
   Copy-Item .env.example .env
   py -3.11 -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(32)); print('SETUP_TOKEN=' + secrets.token_urlsafe(32))"
   ```

   In your new `.env`, replace `JWT_SECRET` and `SETUP_TOKEN` with the generated lines. Choose a local database password using letters and digits and put the same value in `POSTGRES_PASSWORD` and the password portion of `DATABASE_URL`. Keep your `.env` private. A new Docker installation creates its own database with its own manager account, employees, and camera settings.

2. Install the Windows inference worker for live cameras, detection, and face enrollment.

   ```powershell
   # Build the patched Pillow dependency with the Visual Studio C++ tools
   # and vcpkg. See docs/DEPENDENCIES.md for prerequisites.
   vcpkg install --classic libjpeg-turbo:x64-windows-static-md zlib:x64-windows-static-md
   $env:JPEG_ROOT = Join-Path (Split-Path (Get-Command vcpkg.exe).Source) 'installed\x64-windows-static-md'
   $env:ZLIB_ROOT = $env:JPEG_ROOT
   py -3.11 -m venv services\inference\.venv
   .\services\inference\.venv\Scripts\python.exe -m pip install -r services\inference\requirements.txt
   ```

3. Open Docker Desktop and wait until it is running. Double-click `start.bat` to build the API and website, apply database migrations, and start the services and worker.
4. Open the dashboard and choose **Create manager account**. Enter your email, choose a password with at least 15 characters, and paste your local `SETUP_TOKEN` value. Setup signs you in automatically. If sign-in needs to be retried, use the email and password you just chose. After setup, remove the token line from your local `.env`. [Open the local dashboard](http://localhost:3000)
5. To verify the installation, generate a synthetic file camera, create a department in **Cameras**, add the file camera to it, and click **Start → View Live**. [Multi-camera demo guide](docs/MULTI_CAMERA_DEMO.md)

On later runs, open Docker Desktop and double-click `start.bat`.

See [Architecture](docs/ARCHITECTURE.md) for how the services fit together and the [demo checklist](docs/DEMO_CHECKLIST.md) for browser checks.

The [security review](docs/SECURITY.md#security-audit-of-c79d340) covers the current demo, dependency checks and open privacy risks. Review these findings before using real employee data.

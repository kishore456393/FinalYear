# Multi-camera demo

Use a disposable demo site running the API, web and Windows inference at schema revision `0015`. These steps are manual browser checks. Automated tests covered the API, inference and database behavior. Browser rendering and real cameras still need separate checks.

## Dashboard navigation

Open **Management / Cameras** to configure a department and start its cameras. Under **Monitoring / Live**, open a camera's focus view for a larger image and rule diagnostics. **Monitoring / Alerts** opens the evidence review queue. The sun or moon button changes the theme and remembers the choice in the current browser. On a phone, swipe the navigation row to reach additional sections.

## Generate file cameras

From the project root, run this in PowerShell. It prints a new temporary directory containing seven distinct MJPEG files with moving geometric markers. Enter a file's absolute Windows path as the private source when adding a camera. These files exercise streaming, scheduling and coverage. They contain no recorded people.

```powershell
@"
import tempfile
from pathlib import Path
import cv2
import numpy as np

directory = Path(tempfile.mkdtemp(prefix="workplace-file-cameras-"))
for camera in range(1, 8):
    path = directory / f"camera-{camera}.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (480, 320))
    assert writer.isOpened()
    for tick in range(100):
        frame = np.zeros((320, 480, 3), np.uint8)
        cv2.circle(frame, (30 + 4*tick, 160), 18, (40, 180, 100), -1)
        cv2.putText(frame, f"Camera {camera}  Frame {tick}", (20, 48), 0, 0.9, (255,255,255), 2)
        writer.write(frame)
    writer.release()
print(directory)
"@ | services/inference/.venv/Scripts/python.exe -
```

For the fusion walkthrough, generate a second clip using the repository's synthetic phone-hold scene. Both camera records can point to this file. The image is a synthetic fixture used in the opt-in detector replay.

```powershell
@"
import tempfile
from pathlib import Path
import cv2

scene = cv2.imread("services/inference/tests/fixtures/synthetic_phone_hold.png")
assert scene is not None
h, w = scene.shape[:2]
scene = cv2.resize(scene, (960, round(960*h/w)))
h, w = scene.shape[:2]
path = Path(tempfile.mkdtemp(prefix="station-proof-")) / "phone.avi"
writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (w,h))
assert writer.isOpened()
for _ in range(200):
    writer.write(scene)
writer.release()
print(path)
"@ | services/inference/.venv/Scripts/python.exe -
```

## Browser walkthrough

1. **Department setup and access.** In Cameras, select **Create department** and enter a name. From its card, select **Add new camera** and enter the source. Use **Add existing camera** to move a stopped camera from another department. Each camera belongs to one department at a time. The dashboard fills in the internal area when you add the camera. Sign in as a manager restricted to another department. Check that the cameras disappear and that replaying their media links is denied.
2. **Scheduling.** Add four file cameras to the department. Click **Start** on its card, then open Live. Watch all four frame counters advance under the department name. In Settings set the active cap to two and save. After the maintenance poll, check two live and two waiting. Click **Stop camera** on one active camera and verify that one waiting camera starts. Restore the cap to six.
3. **Live and focus.** Collapse and reopen an active department. Focus on a live tile. Check the larger image, diagnostic controls, keyboard focus, Escape, narrow layout and dark mode. Stop the department and verify it disappears from Live.
4. **Fusion.** Configure two stopped single-workstation cameras with the same station ID. Generate a station ID in the first camera editor and copy the ID into the second. Point both cameras at the synthetic phone clip and start their department together. Use the Demo activity profile. Open a phone-use alert and check for two views of the activity. The synthetic upload test below separately verifies unequal proof scores and retry stability.
5. **Regions and enrollment.** Set a camera to several-workstation mode. Add a region, paste the matching station ID and adjust its normalized edges in the preview. Save and reopen. In Employees, select **Add employee**, select the camera's department and use a synthetic consenting employee record to check the registration fields. Check the identity fixture tests for competing templates, cross-department sightings and expiry.
6. **Coverage and reports.** Start the department, allow two maintenance polls, stop one camera and wait two more polls. Look for the no-coverage range in Live while the department is active and in Reports. Select department, area, camera and dates, then inspect the exported CSV. A supporting camera should match its event. Toggles for shared FPS, minimum FPS, cap, fusion window and supporting-image retention are in Settings. Use the retention test below to exercise expiry on disposable files.
7. **Deletion.** In Cameras, create a disposable department and add a camera. Try deleting the department with the camera attached and no destination selected. Then stop the camera, open **Delete department**, select a destination and confirm **Move and delete**. Verify that the camera appears under the destination and past alerts and coverage remain associated with the original department in Reports.

## Automated checks

Run these commands from the project root using the installed project environments.

```powershell
services/api/.venv/Scripts/python.exe -m pytest -q services/api/tests/test_events.py services/api/tests/test_shifts.py services/api/tests/test_monitor.py
services/inference/.venv/Scripts/python.exe -m pytest -q -s services/inference/tests/test_observations.py services/inference/tests/test_low_rate_clip.py
services/api/.venv/Scripts/python.exe services/api/tests/smoke_department_migration.py
$env:PYTHONPATH=(Resolve-Path services/inference).Path
$env:YOLO_CONFIG_DIR=(Resolve-Path services/inference/data).Path
$env:YOLO_OFFLINE='true'
services/inference/.venv/Scripts/python.exe services/inference/tests/measure_rule_rates.py
services/inference/.venv/Scripts/python.exe services/inference/tests/benchmark_camera_budget.py
services/inference/.venv/Scripts/python.exe services/inference/tests/benchmark_camera_budget.py --synthetic-person
```

The final disposable integration smoke used the synthetic grid path. Four signed streams each delivered two 320-pixel tiles, focus delivered 480-pixel frames, and stopping the cameras produced four gaps in the coverage report.

## Measurements

The RTX 3050 Laptop GPU had 4,096 MiB of device memory. The device-wide baseline was 749 MiB. Each load was sampled for about 12 seconds. Device peaks include other GPU clients. The geometric fixture produced zero person tracks, so face matching and per-person phone crops were idle. A separate colour-coded clip supplied repeatable observations to the production phone and inactivity rules. Replaying the synthetic phone-hold video through the installed pose and phone models at all four rates reproduced the firing times below. The rule implementation needed no timing change.

| Cameras | Measured FPS per camera | Total FPS | Peak device memory (MiB) | Peak PyTorch reservation (MiB) | Rule input FPS | Phone fired (s) | Inactivity fired (s) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 10.04 | 10.04 | 929 | 90 | 10 | 4.8 | 10.0 |
| 2 | 5.02, 4.94 | 9.96 | 930 | 90 | 5 | 4.8 | 10.0 |
| 4 | 2.49 each | 9.96 | 1,022 | 90 | 2.5 | 5.2 | 10.0 |
| 6 | 1.99 each | 11.94 | 1,003 | 90 | 2 | 5.0 | 10.0 |

### Detected-person benchmark

On the synthetic phone-hold scene the worker tracked one person in every camera and ran its phone checks. No face templates were enrolled. The device baseline was 667 MiB and peak PyTorch reservation was 100 MiB at every load. The device figures are the highest total usage sampled by nvidia-smi during each measurement.

| Cameras | Measured FPS per camera | Total FPS | Peak device memory (MiB) |
|---:|---|---:|---:|
| 1 | 9.94 | 9.94 | 905 |
| 2 | 5.04, 4.96 | 10.00 | 965 |
| 4 | 2.48 each | 9.92 | 954 |
| 6 | 2.06, five at 1.98 | 11.96 | 936 |

The final opt-in suite passed 71 API, 24 inference and 14 web tests. The production web build, TypeScript checks, Ruff checks and both Python dependency audits passed. npm audit found zero vulnerabilities.

## Migration SQL

The following PostgreSQL SQL was generated offline by Alembic. The migration smoke test independently applied, reversed and reapplied the revisions on RAM-only PostgreSQL. Downgrades remove multi-camera metadata. Keep downgrade testing on the disposable database.

### Upgrade

```sql
BEGIN;

-- Running upgrade 0009 -> 0010

CREATE TABLE departments (
        org_id uuid REFERENCES orgs(id), id uuid NOT NULL, name text NOT NULL,
        PRIMARY KEY(org_id,id), UNIQUE(org_id,name));

CREATE TABLE areas (
        org_id uuid NOT NULL, id uuid NOT NULL, department_id uuid NOT NULL,
        name text NOT NULL, PRIMARY KEY(org_id,id), UNIQUE(org_id,department_id,name),
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id));

CREATE TABLE manager_departments (
        org_id uuid NOT NULL, user_id uuid NOT NULL, department_id uuid NOT NULL,
        PRIMARY KEY(org_id,user_id,department_id),
        FOREIGN KEY(org_id,user_id) REFERENCES users(org_id,id) ON DELETE CASCADE,
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id) ON DELETE CASCADE);

CREATE TABLE department_access_changes (
        org_id uuid NOT NULL,id uuid NOT NULL,manager_id uuid NOT NULL,
        restricted boolean NOT NULL, department_count integer NOT NULL,
        at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(org_id,id),
        FOREIGN KEY(org_id,manager_id) REFERENCES users(org_id,id));

ALTER TABLE users ADD COLUMN department_restricted boolean NOT NULL DEFAULT false;

INSERT INTO departments SELECT id,id,'Unassigned' FROM orgs;

INSERT INTO areas SELECT id,id,id,'Unassigned' FROM orgs;

INSERT INTO departments SELECT org_id,gen_random_uuid(),department
        FROM (SELECT DISTINCT org_id,department FROM employees WHERE department <> '') AS names
        ON CONFLICT (org_id,name) DO NOTHING;

ALTER TABLE cameras ADD COLUMN area_id uuid;

UPDATE cameras SET area_id=org_id;

ALTER TABLE cameras ALTER COLUMN area_id SET NOT NULL;

ALTER TABLE cameras ADD FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id);

CREATE INDEX ix_cameras_org_area ON cameras(org_id,area_id);

ALTER TABLE employees ADD COLUMN department_id uuid;

UPDATE employees e SET department_id=d.id FROM departments d
        WHERE e.org_id=d.org_id AND d.name=COALESCE(NULLIF(e.department,''),'Unassigned');

ALTER TABLE employees ALTER COLUMN department_id SET NOT NULL;

ALTER TABLE employees ADD FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id);

CREATE INDEX ix_employees_org_department ON employees(org_id,department_id);

ALTER TABLE events ADD COLUMN recorded_area_id uuid;

UPDATE events SET recorded_area_id=org_id;

ALTER TABLE events ALTER COLUMN recorded_area_id SET NOT NULL;

ALTER TABLE events ADD FOREIGN KEY(org_id,recorded_area_id) REFERENCES areas(org_id,id);

CREATE INDEX ix_events_org_area_time ON events(org_id,recorded_area_id,rule_fired_at);

UPDATE alembic_version SET version_num='0010' WHERE alembic_version.version_num = '0009';

-- Running upgrade 0010 -> 0011

CREATE TABLE event_views (
        org_id uuid NOT NULL, view_id uuid NOT NULL, event_id uuid NOT NULL,
        camera_id uuid NOT NULL, area_id uuid NOT NULL, station_id uuid,
        snapshot_key text, clarity_score double precision NOT NULL,
        is_primary boolean NOT NULL, captured_at timestamptz NOT NULL,
        PRIMARY KEY(org_id,view_id), UNIQUE(org_id,event_id,camera_id),
        FOREIGN KEY(org_id,event_id) REFERENCES events(org_id,event_id),
        FOREIGN KEY(org_id,camera_id) REFERENCES cameras(org_id,id),
        FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id),
        CHECK (clarity_score BETWEEN 0 AND 1));

CREATE UNIQUE INDEX uq_event_primary ON event_views(org_id,event_id)
                  WHERE is_primary;

INSERT INTO event_views(org_id,view_id,event_id,camera_id,area_id,
                  snapshot_key,clarity_score,is_primary,captured_at)
                  SELECT org_id,event_id,event_id,camera_id,recorded_area_id,snapshot_key,
                  0,true,rule_fired_at FROM events;

UPDATE alembic_version SET version_num='0011' WHERE alembic_version.version_num = '0010';

-- Running upgrade 0011 -> 0012

ALTER TABLE cameras ADD COLUMN mode text NOT NULL DEFAULT 'single' CHECK (mode IN ('single', 'several'));

ALTER TABLE cameras ADD COLUMN station_id uuid CHECK (mode = 'single' OR station_id IS NULL);

UPDATE alembic_version SET version_num='0012' WHERE alembic_version.version_num = '0011';

-- Running upgrade 0012 -> 0013

ALTER TABLE cameras ADD COLUMN regions json NOT NULL DEFAULT '[]';

CREATE TABLE shift_assignments (
        org_id uuid NOT NULL,id uuid NOT NULL,department_id uuid NOT NULL,station_id uuid NOT NULL,
        employee_id uuid NOT NULL,starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,
        PRIMARY KEY(org_id,id),CHECK(ends_at>starts_at),
        FOREIGN KEY(org_id,employee_id) REFERENCES employees(org_id,id) ON DELETE CASCADE,
        FOREIGN KEY(org_id,department_id) REFERENCES departments(org_id,id),
        UNIQUE(org_id,department_id,station_id,starts_at));

UPDATE alembic_version SET version_num='0013' WHERE alembic_version.version_num = '0012';

-- Running upgrade 0013 -> 0014

CREATE TABLE coverage_periods(org_id uuid NOT NULL,camera_id uuid NOT NULL,
        area_id uuid NOT NULL,starts_at timestamptz NOT NULL,ends_at timestamptz NOT NULL,
        live boolean NOT NULL,PRIMARY KEY(org_id,camera_id,starts_at),
        FOREIGN KEY(org_id,camera_id) REFERENCES cameras(org_id,id),
        FOREIGN KEY(org_id,area_id) REFERENCES areas(org_id,id),CHECK(ends_at>=starts_at));

CREATE TABLE retention_runs(org_id uuid REFERENCES orgs(id),at timestamptz NOT NULL,
        removed integer NOT NULL,failed integer NOT NULL,PRIMARY KEY(org_id,at));

UPDATE alembic_version SET version_num='0014' WHERE alembic_version.version_num = '0013';

-- Running upgrade 0014 -> 0015

ALTER TABLE departments ADD COLUMN archived BOOLEAN DEFAULT false NOT NULL;

UPDATE alembic_version SET version_num='0015' WHERE alembic_version.version_num = '0014';

COMMIT;
```

### Downgrade

```sql
BEGIN;

-- Running downgrade 0015 -> 0014

ALTER TABLE departments DROP COLUMN archived;

UPDATE alembic_version SET version_num='0014' WHERE alembic_version.version_num = '0015';

-- Running downgrade 0014 -> 0013

DROP TABLE retention_runs;

DROP TABLE coverage_periods;

UPDATE alembic_version SET version_num='0013' WHERE alembic_version.version_num = '0014';

-- Running downgrade 0013 -> 0012

DROP TABLE shift_assignments;

ALTER TABLE cameras DROP COLUMN regions;

UPDATE alembic_version SET version_num='0012' WHERE alembic_version.version_num = '0013';

-- Running downgrade 0012 -> 0011

ALTER TABLE cameras DROP COLUMN station_id;

ALTER TABLE cameras DROP COLUMN mode;

UPDATE alembic_version SET version_num='0011' WHERE alembic_version.version_num = '0012';

-- Running downgrade 0011 -> 0010

DROP TABLE event_views;

UPDATE alembic_version SET version_num='0010' WHERE alembic_version.version_num = '0011';

-- Running downgrade 0010 -> 0009

ALTER TABLE events DROP COLUMN recorded_area_id;

ALTER TABLE employees DROP COLUMN department_id;

ALTER TABLE cameras DROP COLUMN area_id;

ALTER TABLE users DROP COLUMN department_restricted;

DROP TABLE department_access_changes;

DROP TABLE manager_departments;

DROP TABLE areas;

DROP TABLE departments;

UPDATE alembic_version SET version_num='0009' WHERE alembic_version.version_num = '0010';

COMMIT;
```

"use client";
import { useQuery } from "@tanstack/react-query";
import { ImageOff, Plus, ScanFace, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type Employee } from "../lib/api";
import { useDepartments } from "./departments";
import { Enrollment } from "./enrollment";
import { Badge, Empty, Modal, Notice, Skeleton, Table } from "./workspace-ui";

function Editor({
  row,
  close,
  saved,
  enroll,
  changed,
}: {
  row?: Employee;
  close: () => void;
  saved: (message: string) => void;
  enroll: (employee: Employee) => void;
  changed: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [captures, setCaptures] = useState(row?.captures ?? []);
  const [captureNotice, setCaptureNotice] = useState("");
  const departments = useDepartments();
  const [data, setData] = useState({
    name: row?.name ?? "",
    code: row?.code ?? "",
    department: row ? row.department || "Unassigned" : "",
    consent: row?.consent ?? false,
    is_active: row?.is_active ?? true,
  });
  async function save(e: FormEvent) {
    e.preventDefault();
    if (row?.consent && (!data.consent || !data.is_active) && !confirm) {
      setConfirm(true);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { is_active, ...create } = data;
      await api(row ? "employees/" + row.id : "employees", {
        method: row ? "PATCH" : "POST",
        body: JSON.stringify(row ? data : create),
      });
      saved(row ? "Employee changes saved." : "Employee added.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save employee.");
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!row || !window.confirm("Delete this employee and their face templates?"))
      return;
    setBusy(true);
    setError("");
    try {
      await api("employees/" + row.id, { method: "DELETE" });
      saved("Employee deleted.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete employee.");
    } finally {
      setBusy(false);
    }
  }
  async function removeCapture(pose: string) {
    if (!row || !window.confirm(`Remove the ${pose} capture?`)) return;
    setBusy(true);
    setError("");
    setCaptureNotice("");
    try {
      await api(`employees/${row.id}/enroll/${pose}`, { method: "DELETE" });
      setCaptures((current) => current.filter((capture) => capture.pose !== pose));
      setCaptureNotice(`Removed the ${pose} capture.`);
      changed();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not remove capture.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal drawer title={row ? "Edit employee" : "Add employee"} close={close}>
      <form className="stack" onSubmit={save}>
        {(["name", "code"] as const).map((key, i) => (
          <label className="field" key={key}>
            {["Full name", "Employee code"][i]}
            <input
              value={data[key]}
              maxLength={[120, 40][i]}
              required
              onChange={(e) => setData({ ...data, [key]: e.target.value })}
            />
          </label>
        ))}
        <label className="field">Department
          <select required value={data.department} onChange={(event) =>
            setData({ ...data, department: event.target.value })}>
            <option value="" disabled>Select a department</option>
            {departments.data?.map(department =>
              <option key={department.id} value={department.name}>{department.name}</option>,
            )}
            {data.department && !departments.data?.some(department => department.name === data.department) &&
              <option value={data.department} disabled>{data.department}</option>}
          </select>
        </label>
        <p>Choose the department that contains this employee’s cameras.</p>
        {departments.error && <Notice error>{departments.error.message}</Notice>}
        {row && (
          <label className="check">
            <input
              type="checkbox"
              checked={data.is_active}
              onChange={(e) =>
                setData({ ...data, is_active: e.target.checked })
              }
            />
            Active employee
          </label>
        )}
        <label className="check">
          <input
            type="checkbox"
            required={!row}
            checked={data.consent}
            onChange={(e) => setData({ ...data, consent: e.target.checked })}
          />
          Written consent for workplace face identification
        </label>
        {confirm && (
          <Notice>
            Saving this change withdraws consent and deletes enrolled face
            templates.
          </Notice>
        )}
        {error && <Notice error>{error}</Notice>}
        <button className="action" disabled={busy || !departments.data?.some(department => department.name === data.department)}>
          {busy ? "Saving…" : confirm ? "Confirm change" : "Save employee"}
        </button>
        {row && (
          <button type="button" className="action quiet" disabled={busy} onClick={remove}>
            Delete employee
          </button>
        )}
      </form>
      {row && (
        <section className="stack">
          <h3>Enrollment captures</h3>
          {captures.length === 0 && <p>No saved captures.</p>}
          <ul>
            {captures.map(({ pose, quality }) => (
              <li key={pose}>
                <ImageOff size={20} aria-label="Photo is discarded after enrollment" />
                {" "}{pose} · {Math.round(quality * 100)}% quality{" "}
                <button type="button" disabled={busy} onClick={() => void removeCapture(pose)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
          {captureNotice && <Notice>{captureNotice}</Notice>}
          {row.consent && row.is_active && captures.length < 5 && (
            <button
              type="button"
              className="action quiet"
              disabled={busy}
              onClick={() => enroll({ ...row, captures, poses: captures.map(({ pose }) => pose) })}
            >
              Add photos
            </button>
          )}
        </section>
      )}
    </Modal>
  );
}

export function Employees() {
  const list = useQuery({
    queryKey: ["employees"],
    queryFn: () => api<Employee[]>("employees"),
  });
  const [query, setQuery] = useState("");
  const [dialog, setDialog] = useState<"edit" | "enroll" | "identify">();
  const [row, setRow] = useState<Employee>();
  const [notice, setNotice] = useState("");
  const rows = (list.data ?? []).filter((e) =>
    [e.name, e.code, e.department].some((s) =>
      s.toLowerCase().includes(query.trim().toLowerCase()),
    ),
  );
  function open(mode: typeof dialog, employee?: Employee) {
    setRow(employee);
    setDialog(mode);
    setNotice("");
  }
  return (
    <>
      <div className="toolbar">
        <label className="search">
          <Search size={17} />
          <input
            aria-label="Search employees"
            placeholder="Search employees"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <button className="action quiet" onClick={() => open("identify")}>
          <ScanFace size={17} />
          Who is this?
        </button>
        <button className="action" onClick={() => open("edit")}>
          <Plus size={17} />
          Add employee
        </button>
      </div>
      {notice && <Notice>{notice}</Notice>}
      {list.isPending ? (
        <Skeleton />
      ) : list.error ? (
        <Notice error>
          {list.error.message}{" "}
          <button onClick={() => list.refetch()}>Retry</button>
        </Notice>
      ) : !rows.length ? (
        <Empty>
          {query
            ? "No employees match your search."
            : "Add your first employee to begin enrollment."}
        </Empty>
      ) : (
        <Table
          columns={[
            "Employee",
            "Department",
            "Status",
            "Face enrollment",
            "Actions",
          ]}
        >
          {rows.map((e) => (
            <tr key={e.id}>
              <td>
                <strong>{e.name}</strong>
                <small>{e.code}</small>
              </td>
              <td>{e.department || "—"}</td>
              <td>
                <Badge tone={e.is_active ? "ok" : ""}>
                  {e.is_active ? "Active" : "Inactive"}
                </Badge>
              </td>
              <td>
                {e.consent
                  ? e.poses.length + " / 5 captures"
                  : "Consent withdrawn"}
              </td>
              <td>
                <button onClick={() => open("edit", e)}>Edit</button>
                {e.consent && e.is_active && e.poses.length < 5 && (
                  <button onClick={() => open("enroll", e)}>Enroll</button>
                )}
              </td>
            </tr>
          ))}
        </Table>
      )}
      {dialog === "edit" && (
        <Editor
          row={row}
          enroll={(employee) => open("enroll", employee)}
          changed={() => void list.refetch()}
          close={() => setDialog(undefined)}
          saved={(message) => {
            setDialog(undefined);
            setNotice(message);
            void list.refetch();
          }}
        />
      )}
      {(dialog === "enroll" || dialog === "identify") && (
        <Enrollment
          employee={row}
          close={() => setDialog(undefined)}
          changed={() => void list.refetch()}
        />
      )}
    </>
  );
}

"use client";
import { useQuery } from "@tanstack/react-query";
import { Plus, ScanFace, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type Employee } from "../lib/api";
import { Enrollment } from "./enrollment";
import { Badge, Empty, Modal, Notice, Skeleton, Table } from "./workspace-ui";

function Editor({
  row,
  close,
  saved,
}: {
  row?: Employee;
  close: () => void;
  saved: (message: string) => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [data, setData] = useState({
    name: row?.name ?? "",
    code: row?.code ?? "",
    department: row?.department ?? "",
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
      saved("Employee saved.");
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
  return (
    <Modal drawer title={row ? "Edit employee" : "Add employee"} close={close}>
      <form className="stack" onSubmit={save}>
        {(["name", "code", "department"] as const).map((key, i) => (
          <label className="field" key={key}>
            {["Full name", "Employee code", "Department"][i]}
            <input
              value={data[key]}
              maxLength={[120, 40, 100][i]}
              required={i < 2}
              onChange={(e) => setData({ ...data, [key]: e.target.value })}
            />
          </label>
        ))}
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
        <button className="action" disabled={busy}>
          {busy ? "Saving…" : confirm ? "Confirm change" : "Save employee"}
        </button>
        {row && (
          <button type="button" className="action quiet" disabled={busy} onClick={remove}>
            Delete employee
          </button>
        )}
      </form>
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

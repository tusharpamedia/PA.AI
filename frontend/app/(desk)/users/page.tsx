"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useCurrentUser, useOrganizationScope } from "@/components/Shell";
import { createUser, deleteUser, errorText, updateUser, users } from "@/lib/api";
import type { DashboardRole, Organization, User } from "@/lib/types";

const roles: DashboardRole[] = ["normal", "admin", "super_admin"];
const organizations: Organization[] = ["PA", "HOMMEA"];

const roleLabel: Record<DashboardRole, string> = {
  normal: "Normal user",
  admin: "Admin",
  super_admin: "Super admin",
};

export default function UsersPage() {
  const router = useRouter();
  const actor = useCurrentUser();
  const scope = useOrganizationScope();
  const [current, setCurrent] = useState<User | null>(null);
  const [items, setItems] = useState<User[] | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<DashboardRole>("normal");
  const [organization, setOrganization] = useState<Organization>("PA");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load(actor: User) {
    const list = await users();
    setItems(list);
    setCurrent(actor);
  }

  useEffect(() => {
    if (!actor) return;
    if (actor.role === "normal") {
      router.replace("/projects");
      return;
    }
    let cancelled = false;
    setCurrent(actor);
    setItems(null);
    setError("");
    load(actor).catch((caught) => {
      if (!cancelled) setError(errorText(caught, "Users could not be loaded."));
    });
    return () => {
      cancelled = true;
    };
  }, [actor, router, scope]);

  function canEdit(person: User) {
    if (!current) return false;
    if (current.role === "super_admin") return person.id !== current.id;
    return person.role === "normal";
  }

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    try {
      await createUser({
        username,
        password,
        role,
        organization: current?.role === "super_admin" && role !== "super_admin" ? organization : undefined,
      });
      setUsername("");
      setPassword("");
      setRole("normal");
      setMessage("User created.");
      if (current) await load(current);
    } catch (caught) {
      setError(errorText(caught, "Could not create that user."));
    }
  }

  async function onDelete(person: User) {
    setError("");
    if (!window.confirm(`Delete ${person.username}? This cannot be undone.`)) return;
    try {
      await deleteUser(person.id);
      if (editingId === person.id) setEditingId(null);
      if (current) await load(current);
    } catch (caught) {
      setError(errorText(caught, "Could not delete that user."));
    }
  }

  const assignable = current?.role === "super_admin" ? roles : roles.filter((item) => item === "normal");

  return (
    <div className="max-w-4xl">
      <p className="eyebrow">People</p>
      <h1 className="page-title">Users</h1>
      <p className="mt-2 max-w-2xl text-[var(--muted)]">
        {current?.role === "super_admin"
          ? scope
            ? `Showing people in ${scope}. Choose Both organizations in the sidebar to see PA and HOMMEA together.`
            : "Showing people in PA and HOMMEA. Use the sidebar to look at one organization."
          : current?.organization
            ? `You belong to ${current.organization}. This list is only people in ${current.organization}.`
            : "Your account is not assigned to PA or HOMMEA yet, so there is no one to show. A super admin needs to assign your organization."}
      </p>
      {error ? (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-[#f8e6e1] px-3 py-2 text-sm text-[var(--clay)]">
          <p>{error}</p>
          {current ? <button className="btn" type="button" onClick={() => load(current).catch((caught) => setError(errorText(caught, "Users could not be loaded.")))}>Try again</button> : null}
        </div>
      ) : null}
      {message ? <p className="mt-4 rounded-xl bg-[#e5f4ef] px-3 py-2 text-sm text-[var(--teal)]">{message}</p> : null}

      <form className="card mt-6 grid gap-4 p-5 md:grid-cols-2" onSubmit={onCreate}>
        <h2 className="text-xl md:col-span-2">Add a user</h2>
        <label className="block text-sm">
          Username
          <input className="field mt-1" value={username} onChange={(event) => setUsername(event.target.value)} />
        </label>
        <label className="block text-sm">
          Password
          <input className="field mt-1" type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        <label className="block text-sm">
          Role
          <select className="field mt-1" value={role} onChange={(event) => setRole(event.target.value as DashboardRole)}>
            {assignable.map((item) => (
              <option key={item} value={item}>{roleLabel[item]}</option>
            ))}
          </select>
        </label>
        {current?.role === "super_admin" && role !== "super_admin" ? (
          <label className="block text-sm">
            Organization
            <select className="field mt-1" value={organization} onChange={(event) => setOrganization(event.target.value as Organization)}>
              {organizations.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </select>
          </label>
        ) : (
          <p className="self-end text-sm text-[var(--muted)]">
            {role === "super_admin" ? "A super admin sees both organizations." : `Organization: ${current?.organization || "yours"}`}
          </p>
        )}
        <div className="md:col-span-2">
          <button className="btn btn-primary" type="submit">Create user</button>
        </div>
      </form>

      {items === null && !error ? <p className="mt-6 text-[var(--muted)]">Loading users…</p> : null}
      {items && items.length === 0 ? (
        <p className="mt-6 rounded-2xl border border-dashed border-[var(--line)] p-6 text-[var(--muted)]">
          {current?.role === "admin" && !current.organization
            ? "No organization is assigned to your account."
            : `No users in ${scope || current?.organization || "this view"} yet.`}
        </p>
      ) : null}
      <ul className="mt-6 space-y-3">
        {items?.map((person) => (
          <li key={person.id} className="card px-4 py-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-medium">{person.username}</p>
                <p className="mt-1 text-sm text-[var(--muted)]">
                  {roleLabel[person.role]}
                  {" · "}
                  {person.role === "super_admin" ? "PA and HOMMEA" : person.organization || "No organization yet"}
                  {" · "}
                  {person.is_active ? "Active" : "Inactive"}
                  {person.id === current?.id ? " · You" : ""}
                </p>
              </div>
              {canEdit(person) ? (
                <div className="flex gap-2">
                  <button className="btn btn-ink" type="button" onClick={() => setEditingId(editingId === person.id ? null : person.id)}>
                    {editingId === person.id ? "Close" : "Edit"}
                  </button>
                  <button className="btn text-[var(--clay)]" type="button" onClick={() => onDelete(person)}>Delete</button>
                </div>
              ) : null}
            </div>
            {editingId === person.id && current ? (
              <EditUser
                person={person}
                actor={current}
                assignable={assignable}
                onCancel={() => setEditingId(null)}
                onSaved={async (text) => {
                  setMessage(text);
                  setEditingId(null);
                  await load(current);
                }}
                onError={setError}
              />
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function EditUser({
  person,
  actor,
  assignable,
  onCancel,
  onSaved,
  onError,
}: {
  person: User;
  actor: User;
  assignable: DashboardRole[];
  onCancel: () => void;
  onSaved: (message: string) => Promise<void>;
  onError: (message: string) => void;
}) {
  const [username, setUsername] = useState(person.username);
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<DashboardRole>(person.role);
  const [organization, setOrganization] = useState<Organization>(person.organization || "PA");
  const [active, setActive] = useState(person.is_active);
  const [saving, setSaving] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    onError("");
    setSaving(true);
    try {
      await updateUser(person.id, {
        username,
        role,
        is_active: active,
        ...(password ? { password } : {}),
        ...(actor.role === "super_admin" && role !== "super_admin" ? { organization } : {}),
      });
      await onSaved(`Saved changes for ${username}.`);
    } catch (caught) {
      onError(errorText(caught, "Could not save that user."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="mt-4 grid gap-3 border-t border-[var(--line)] pt-4 md:grid-cols-2" onSubmit={onSubmit}>
      <label className="block text-sm">
        Username
        <input className="field mt-1" value={username} onChange={(event) => setUsername(event.target.value)} />
      </label>
      <label className="block text-sm">
        New password
        <input className="field mt-1" type="password" value={password} placeholder="Leave blank to keep the current password" onChange={(event) => setPassword(event.target.value)} />
      </label>
      <label className="block text-sm">
        Role
        <select className="field mt-1" value={role} onChange={(event) => setRole(event.target.value as DashboardRole)}>
          {roles.map((item) => (
            <option key={item} value={item} disabled={!assignable.includes(item) && item !== person.role}>
              {roleLabel[item]}
            </option>
          ))}
        </select>
      </label>
      {actor.role === "super_admin" && role !== "super_admin" ? (
        <label className="block text-sm">
          Organization
          <select className="field mt-1" value={organization} onChange={(event) => setOrganization(event.target.value as Organization)}>
            {organizations.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
      ) : (
        <p className="self-end text-sm text-[var(--muted)]">
          {role === "super_admin" ? "Super admins are not assigned to one organization." : "Organization stays with your organization."}
        </p>
      )}
      <label className="flex items-center gap-2 text-sm md:col-span-2">
        <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
        Active. An inactive person cannot sign in.
      </label>
      <div className="flex gap-2 md:col-span-2">
        <button className="btn btn-primary" type="submit" disabled={saving}>{saving ? "Saving…" : "Save"}</button>
        <button className="btn" type="button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

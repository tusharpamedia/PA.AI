"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useCurrentUser } from "@/components/Shell";
import { createUser, deleteUser, errorText, updateUser, users } from "@/lib/api";
import type { DashboardRole, Organization, User } from "@/lib/types";

const roles: DashboardRole[] = ["normal", "admin", "super_admin"];
const organizations: Organization[] = ["PA", "HOMMEA"];

export default function UsersPage() {
  const router = useRouter();
  const actor = useCurrentUser();
  const [current, setCurrent] = useState<User | null>(null);
  const [items, setItems] = useState<User[] | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<DashboardRole>("normal");
  const [organization, setOrganization] = useState<Organization>("PA");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load(actor: User) {
    const page = await users();
    setItems(page.results);
    setCurrent(actor);
  }

  useEffect(() => {
    if (!actor) return;
    if (actor.role === "normal") {
      router.replace("/projects");
      return;
    }
    load(actor).catch((caught) => setError(errorText(caught, "Users could not be loaded.")));
  }, [actor, router]);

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

  async function onRole(person: User, next: DashboardRole) {
    setError("");
    try {
      await updateUser(person.id, { role: next });
      if (current) await load(current);
    } catch (caught) {
      setError(errorText(caught, "Could not change that role."));
    }
  }

  async function onOrganization(person: User, next: Organization) {
    setError("");
    try {
      await updateUser(person.id, { organization: next });
      if (current) await load(current);
    } catch (caught) {
      setError(errorText(caught, "Could not change that organization."));
    }
  }

  async function onDelete(person: User) {
    setError("");
    try {
      await deleteUser(person.id);
      if (current) await load(current);
    } catch (caught) {
      setError(errorText(caught, "Could not delete that user."));
    }
  }

  const assignable = current?.role === "super_admin" ? roles : roles.filter((item) => item === "normal");

  return (
    <div>
      <p className="text-xs uppercase tracking-[0.16em] text-[var(--teal)]">People</p>
      <h1 className="text-4xl">Dashboard users</h1>
      <p className="mt-2 max-w-2xl text-[var(--muted)]">
        {current?.role === "super_admin"
          ? "You can see people in PA and HOMMEA. An admin only sees their own organization."
          : `You can see people and activity in ${current?.organization || "your organization"}.`}
      </p>
      {error ? <p className="mt-4 text-[var(--clay)]">{error}</p> : null}
      {message ? <p className="mt-4 text-[var(--teal)]">{message}</p> : null}

      <form className="mt-6 grid gap-3 rounded-2xl border border-[var(--line)] bg-[var(--paper-strong)] p-4 md:grid-cols-[1fr_1fr_160px_140px_auto]" onSubmit={onCreate}>
        <input className="rounded-xl border border-[var(--line)] px-3 py-2" placeholder="username" value={username} onChange={(event) => setUsername(event.target.value)} />
        <input className="rounded-xl border border-[var(--line)] px-3 py-2" placeholder="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
        <select className="rounded-xl border border-[var(--line)] px-3 py-2" value={role} onChange={(event) => setRole(event.target.value as DashboardRole)}>
          {assignable.map((item) => (
            <option key={item} value={item}>{item.replace("_", " ")}</option>
          ))}
        </select>
        {current?.role === "super_admin" && role !== "super_admin" ? (
          <select className="rounded-xl border border-[var(--line)] px-3 py-2" value={organization} onChange={(event) => setOrganization(event.target.value as Organization)} aria-label="Organization">
            {organizations.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        ) : (
          <p className="self-center text-sm text-[var(--muted)]">{current?.organization || "Both organizations"}</p>
        )}
        <button className="rounded-xl bg-[var(--teal)] px-4 py-2 text-white" type="submit">Create</button>
      </form>

      {items === null && !error ? <p className="mt-6 text-[var(--muted)]">Loading users…</p> : null}
      <ul className="mt-6 divide-y divide-[var(--line)] rounded-2xl border border-[var(--line)] bg-[var(--paper-strong)]">
        {items?.map((person) => (
          <li key={person.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div>
              <p className="font-medium">{person.username}</p>
              <p className="text-sm text-[var(--muted)]">
                {person.role === "super_admin" ? "PA and HOMMEA" : person.organization || "No organization yet"} · {person.is_active ? "Active" : "Inactive"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {current?.role === "super_admin" && person.role !== "super_admin" ? (
                <select
                  className="rounded-xl border border-[var(--line)] px-3 py-2 text-sm"
                  value={person.organization || "PA"}
                  aria-label={`${person.username} organization`}
                  onChange={(event) => onOrganization(person, event.target.value as Organization)}
                >
                  {organizations.map((item) => (
                    <option key={item} value={item}>{item}</option>
                  ))}
                </select>
              ) : null}
              <select
                className="rounded-xl border border-[var(--line)] px-3 py-2 text-sm"
                value={person.role}
                disabled={!canEdit(person)}
                onChange={(event) => onRole(person, event.target.value as DashboardRole)}
              >
                {roles.map((item) => (
                  <option key={item} value={item} disabled={!assignable.includes(item) && item !== person.role}>
                    {item.replace("_", " ")}
                  </option>
                ))}
              </select>
              {canEdit(person) ? (
                <button className="text-sm text-[var(--clay)]" onClick={() => onDelete(person)}>Delete</button>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

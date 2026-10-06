import { useState } from "react";
import { Link } from "react-router";
import { RoleAvatar } from "../components/RoleAvatar";
import { VbfMark } from "../components/VbfMark";
import { TEAM, slug, type Person } from "../data/team";

function Face({ name, role }: { name: string; role: string }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <RoleAvatar role={role} />;
  return <img className="face" src={`/team/${slug(name)}.jpg`} alt={`Photo of ${name}`} width={88} height={88}
    onError={() => setFailed(true)} />;
}

function PersonCard({ person }: { person: Person }) {
  const favourites = person.favourites ?? [];
  return (
    <li className={person.builder ? "person builder" : "person"}>
      {person.builder && <span className="built">Built this site</span>}
      <Face name={person.name} role={person.role} />
      <div className="p-name">{person.name}</div>
      <div className="p-role">{person.role}</div>
      {favourites.length > 0 && (
        <div className="p-fav">
          <span>Favourite archer{favourites.length > 1 ? "s" : ""}</span>
          {favourites.map((f, i) => (
            <span key={f.name}>{i > 0 && ", "}{f.id ? <Link to={`/archer/${f.id}`}>{f.name}</Link> : f.name}</span>
          ))}
        </div>
      )}
    </li>
  );
}

export function Team() {
  return (
    <>
      <section className="board-head">
        <h1 className="with-mark"><VbfMark size={56} decorative />VBF's Archery Team</h1>
      </section>
      <section className="row1">
        <div className="card">
          <ol className="tree" aria-label="VBF's Archery Team, top of the hierarchy first">
            {TEAM.map((tier) => (
              <li className="tier" key={tier.label}>
                <h4>{tier.label}</h4>
                <ul className="people">
                  {tier.people.map((p) => <PersonCard key={`${tier.label}:${p.name}`} person={p} />)}
                </ul>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </>
  );
}

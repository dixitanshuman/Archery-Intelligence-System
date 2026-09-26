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
        <h1>The team</h1>
        <p>The Vijayi Bharat archery team, from the High Performance Director down.</p>
      </section>
      <section className="row1">
        <div className="card">
          <h3 className="with-mark"><VbfMark size={26} decorative />VBF archery team</h3>
          <p className="sub">Photos to come; until then each circle shows an archery scene for the role</p>
          <ol className="tree" aria-label="VBF archery team, top of the hierarchy first">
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

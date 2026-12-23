import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { AppBar } from "./components/AppBar";
import { signInPath } from "./lib/api";
import { useSession } from "./lib/session";
import { Archer } from "./pages/Archer";
import { Compare } from "./pages/Compare";
import { Competition } from "./pages/Competition";
import { Competitions } from "./pages/Competitions";
import { Home } from "./pages/Home";
import { Leaderboards } from "./pages/Leaderboards";
import { Fun } from "./pages/Fun";
import { Method } from "./pages/Method";
import { NationalRanking } from "./pages/NationalRanking";
import { NotFound } from "./pages/NotFound";
import { SignIn } from "./pages/SignIn";
import { Squad } from "./pages/Squad";
import { Talent } from "./pages/Talent";
import { Team } from "./pages/Team";

function Shell() {
  const session = useSession();
  const location = useLocation();
  if (session.status === "loading") return <div className="loading">Checking your session…</div>;
  if (session.status === "out") return <Navigate to={signInPath(location)} replace />;
  return (
    <>
      <AppBar expiresAt={session.expiresAt} testing={session.testing} />
      <main className="page"><Outlet /></main>
    </>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/signin" element={<SignIn />} />
        <Route element={<Shell />}>
          <Route index element={<Home />} />
          <Route path="archer/:aai" element={<Archer />} />
          <Route path="leaderboards" element={<Leaderboards />} />
          <Route path="national-ranking" element={<NationalRanking />} />
          <Route path="compare" element={<Compare />} />
          <Route path="squad" element={<Squad />} />
          <Route path="talent" element={<Talent />} />
          <Route path="competitions" element={<Competitions />} />
          <Route path="competitions/:id" element={<Competition />} />
          <Route path="fun" element={<Fun />} />
          <Route path="medals" element={<Navigate to="/fun" replace />} />
          <Route path="method" element={<Method />} />
          <Route path="team" element={<Team />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

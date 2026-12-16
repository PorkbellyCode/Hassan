import { useEffect, useState, type MouseEvent } from "react";
import Collect from "./pages/Collect";
import Judgments from "./pages/Judgments";
import Proposals from "./pages/Proposals";
import BuyKorea from "./pages/BuyKorea";

const PAGES = [
  { path: "/", label: "수집", title: "수집 현황" },
  { path: "/judgments", label: "판정", title: "판정 결과" },
  { path: "/proposals", label: "제안서", title: "제안서" },
];

export type Go = (to: string) => void;

export default function App() {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const on = () => setPath(location.pathname);
    addEventListener("popstate", on);
    return () => removeEventListener("popstate", on);
  }, []);
  const page = PAGES.find((p) => p.path === path);
  useEffect(() => {
    document.title = (page?.title ?? "buyKOREA 인콰이어리 수집") + " · 해외 소싱 봇";
  }, [page]);

  const go: Go = (to) => {
    if (to !== location.pathname) history.pushState(null, "", to);
    setPath(to);
    scrollTo(0, 0);
  };
  const link = (e: MouseEvent<HTMLAnchorElement>, to: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    go(to);
  };

  return (
    <>
      <nav className="top" aria-label="화면">
        {PAGES.map((p) => (
          <a key={p.path} href={p.path} aria-current={p === page ? "page" : undefined} onClick={(e) => link(e, p.path)}>
            {p.label}
          </a>
        ))}
      </nav>
      {path === "/buykorea" ? (
        <BuyKorea />
      ) : path === "/judgments" ? (
        <Judgments go={go} />
      ) : path === "/proposals" ? (
        <Proposals />
      ) : (
        <Collect go={go} />
      )}
    </>
  );
}

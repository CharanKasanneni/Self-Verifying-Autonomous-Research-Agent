import { Route, Routes } from "react-router-dom";
import TopBar from "./components/TopBar";
import AskPage from "./pages/AskPage";
import BenchmarksPage from "./pages/BenchmarksPage";
import RunPage from "./pages/RunPage";
import MethodPage from "./pages/MethodPage";

function NotFound() {
  return (
    <div className="page">
      <div className="page-head prose">
        <h1>Page not found</h1>
        <p className="lead">This address has no page. Use the links at the top to go to a page.</p>
      </div>
    </div>
  );
}

/** The app shell: the top bar and the routes. The router is in main.tsx. */
export default function App() {
  return (
    <>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <TopBar />
      <main id="content" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<AskPage />} />
          <Route path="/benchmarks" element={<BenchmarksPage />} />
          <Route path="/benchmarks/:id" element={<RunPage />} />
          <Route path="/method" element={<MethodPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </>
  );
}

import {
  BrowserRouter,
  Route,
  Routes,
} from "react-router-dom";

import HomePage from "./pages/HomePage.jsx";
import IntakePage from "./pages/IntakePage.jsx";
import SurveyPage from "./pages/SurveyPage.jsx";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/"
          element={<HomePage />}
        />

        <Route
          path="/intake"
          element={<IntakePage />}
        />

        <Route
          path="/survey"
          element={<SurveyPage />}
        />
      </Routes>
    </BrowserRouter>
  );
}
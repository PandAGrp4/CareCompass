import { useState } from "react";
import {
  BrowserRouter,
  Route,
  Routes,
} from "react-router-dom";

import HomePage from "./pages/HomePage.jsx";
import IntakePage from "./pages/IntakePage.jsx";
import SurveyPage from "./pages/SurveyPage.jsx";
import ResultsPage from "./pages/ResultsPage.jsx";
import RecoverResultsPage from "./pages/RecoverResultsPage.jsx";
import EditDemographicsPage from "./pages/EditDemographicsPage.jsx";

export default function App() {
  const [surveyResult, setSurveyResult] = useState(null);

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
        <Route path="/intake/review" element={<IntakePage reviewExisting />} />

        <Route
          path="/survey"
          element={<SurveyPage onSaved={setSurveyResult} />}
        />

        <Route path="/results" element={<ResultsPage surveyResult={surveyResult} />} />
        <Route path="/results/recover" element={<RecoverResultsPage onRecovered={setSurveyResult} />} />
        <Route path="/intake/demographics" element={<EditDemographicsPage onSaved={setSurveyResult} />} />
      </Routes>
    </BrowserRouter>
  );
}

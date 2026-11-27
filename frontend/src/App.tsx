import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { ToastProvider } from "./components/ui/Toast";
import DashboardPage from "./features/dashboard/DashboardPage";
import IngestionPage from "./features/ingestion/IngestionPage";
import ChatPage from "./features/chat/ChatPage";
import LibraryPage from "./features/library/LibraryPage";
import DocumentPage from "./features/library/DocumentPage";
import GraphPage from "./features/graph/GraphPage";
import MasterIndexPage from "./features/master-index/MasterIndexPage";
import SystemPage from "./features/system/SystemPage";
import EvaluationPage from "./features/evaluation/EvaluationPage";
import NotFoundPage from "./pages/NotFoundPage";

export default function App() {
  return (
    <ToastProvider>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/ingestion" element={<IngestionPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/library/:docId" element={<DocumentPage />} />
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/master-index" element={<MasterIndexPage />} />
          <Route path="/evaluation" element={<EvaluationPage />} />
          <Route path="/system" element={<SystemPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </ToastProvider>
  );
}

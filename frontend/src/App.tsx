import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { CollectionLogPage } from './pages/CollectionLogPage';
import { HomePage } from './pages/HomePage';
import { LineagePage } from './pages/LineagePage';
import { MethodologyPage } from './pages/MethodologyPage';
import { MovementPage } from './pages/MovementPage';
import { QualityPage } from './pages/QualityPage';
import { SensitivityPage } from './pages/SensitivityPage';
import { TruthLabPage } from './pages/TruthLabPage';
import { VintagesPage } from './pages/VintagesPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AppShell>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/movement" element={<MovementPage />} />
          <Route path="/lineage" element={<LineagePage />} />
          <Route path="/lineage/:indexId" element={<LineagePage />} />
          <Route path="/quality" element={<QualityPage />} />
          <Route path="/vintages" element={<VintagesPage />} />
          <Route path="/sensitivity" element={<SensitivityPage />} />
          <Route path="/collection" element={<CollectionLogPage />} />
          <Route path="/truth-lab" element={<TruthLabPage />} />
          <Route path="/methodology" element={<MethodologyPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
};

export default App;

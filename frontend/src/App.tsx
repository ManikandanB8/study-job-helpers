import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import JobHelper from './pages/JobHelper'
import StudyHelper from './pages/StudyHelper'

export default function App() {
  return (
    <BrowserRouter>
      <nav>
        <NavLink to="/study">Study helper</NavLink>
        <NavLink to="/job">Job helper</NavLink>
      </nav>
      <main>
        <Routes>
          <Route path="/study" element={<StudyHelper />} />
          <Route path="/job" element={<JobHelper />} />
          <Route path="*" element={<Navigate to="/study" replace />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}

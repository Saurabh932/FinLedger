import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Register from './pages/Register'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import ProtectedRoute from './components/ProtectedRoute'
import Transactions from './pages/Transactions'
import Accounts from './pages/Accounts'
import AccountDetails from './pages/AccountDetails'

const Analytics = lazy(() => import('./pages/Analytics'))
const Assistant = lazy(() => import('./pages/Assistant'))

// function LoginPlaceholder() {
//   return (
//     <div className='min-h-screen bg-slate-950 text-white flex items-center justify-center'>
//       <p>
//         Login page is coming next.
//       </p>
//     </div>
//   )
// }

function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/dashboard" replace />} />

      <Route path="/register" element={<Register />} />
      <Route path="/login" element={<Login />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route
          path="/analytics"
          element={
            <Suspense
              fallback={
                <div role="status" className="p-8 text-sm text-[#77736F]">
                  Loading analytics...
                </div>
              }
            >
              <Analytics />
            </Suspense>
          }
        />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/accounts/:accountId" element={<AccountDetails />} />
        <Route
          path="/assistant"
          element={
            <Suspense
              fallback={
                <div role="status" className="p-8 text-sm text-[#77736F]">
                  Loading assistant...
                </div>
              }
            >
              <Assistant />
            </Suspense>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App
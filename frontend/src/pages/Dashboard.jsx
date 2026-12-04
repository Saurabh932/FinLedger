import { useAuth } from '../context/AuthContext'
import { useNavigate } from 'react-router-dom'
import { Wallet, LogOut } from 'lucide-react'

export default function Dashboard() {
    const { user, logout } = useAuth()
    const navigate = useNavigate()

    const handleLogout = () => {
        logout()
        navigate('/login', { replace: true })
    }

    return (
    <div className="min-h-screen bg-slate-950 text-white">
      <header className="border-b border-slate-800">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5">
          <div className="flex items-center gap-3">
            <Wallet className="text-blue-500" />
            <span className="text-xl font-bold">FinLedger</span>
          </div>

          <button
            onClick={handleLogout}
            className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-sm hover:bg-slate-800"
          >
            <LogOut size={16} />
            Logout
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-12">
        <h1 className="text-3xl font-bold">
          Welcome, {user?.full_name}
        </h1>

        <p className="mt-2 text-slate-400">
          You are successfully authenticated.
        </p>

        <div className="mt-8 rounded-xl border border-slate-800 bg-slate-900 p-6">
          <h2 className="text-lg font-semibold">
            Account information
          </h2>

          <div className="mt-5 space-y-3 text-sm">
            <p>
              <span className="text-slate-400">Name: </span>
              {user?.full_name}
            </p>

            <p>
              <span className="text-slate-400">Email: </span>
              {user?.email}
            </p>

            <p>
              <span className="text-slate-400">Role: </span>
              {user?.role}
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
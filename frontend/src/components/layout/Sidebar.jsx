
import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard,
  Wallet,
  ArrowLeftRight,
  Landmark,
  ChartNoAxesCombined,
  Sparkles,
} from 'lucide-react'

const navigation = [
  { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
  { label: 'Accounts', path: '/accounts', icon: Wallet },
  { label: 'Transactions', path: '/transactions', icon: ArrowLeftRight },
  { label: 'Analytics', path: '/analytics', icon: ChartNoAxesCombined },
  { label: 'AI Assistant', path: '/assistant', icon: Sparkles },
]

export default function Sidebar() {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col bg-[#252525] text-white">
      <div className="flex h-20 items-center gap-3 border-b border-white/10 px-7">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#E85028]">
          <Landmark size={21} />
        </div>
        <div>
          <h1 className="text-lg font-semibold tracking-wide">FinLedger</h1>
          <p className="text-xs text-white/45">Financial platform</p>
        </div>
      </div>

      <nav className="flex-1 space-y-2 px-4 py-7">
        <p className="mb-4 px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-white/40">
          Workspace
        </p>

        {navigation.map(({ label, path, icon: Icon, disabled }) => (
          disabled ? (
            <div
              key={label}
              className="flex cursor-not-allowed items-center justify-between rounded-lg px-3 py-3 text-sm text-white/35"
              title="Coming soon"
            >
              <span className="flex items-center gap-3">
                <Icon size={18} />
                {label}
              </span>
              <span className="text-[10px]">Soon</span>
            </div>
          ) : (
            <NavLink
              key={label}
              to={path}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-3 text-sm transition ${
                  isActive
                    ? 'bg-[#E85028] font-medium text-white'
                    : 'text-white/65 hover:bg-white/10 hover:text-white'
                }`
              }
            >
              <Icon size={18} />
              {label}
            </NavLink>
          )
        ))}
      </nav>

      <div className="border-t border-white/10 px-6 py-5">
        <p className="text-xs text-white/40">FinLedger</p>
        <p className="mt-1 text-xs text-white/60">Personal Finance Management</p>
      </div>
    </aside>
  )
}

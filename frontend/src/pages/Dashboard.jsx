
import { Wallet, ShieldCheck, UserRound, Mail } from 'lucide-react'
import { useAuth } from '../context/useAuth'
import AppLayout from '../components/layout/AppLayout'
import AnalyticsSnapshot from '../components/analytics/AnalyticsSnapshot'

export default function Dashboard() {
  const { user } = useAuth()

  return (
    <AppLayout>
      <div className="mx-auto max-w-7xl space-y-8">
        <section>
          <p className="text-sm font-medium text-[#E85028]">
            OVERVIEW
          </p>

          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-[#252525] md:text-3xl">
            Welcome back, {user?.full_name?.split(' ')[0] || 'User'}
          </h1>

          <p className="mt-2 text-sm text-[#77736F]">
            Here's your FinLedger workspace.
          </p>
        </section>

        <section className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
            <div className="flex items-center justify-between">
              <p className="text-sm text-[#77736F]">Account management</p>
              <div className="rounded-xl bg-[#EDE7DF] p-3 text-[#E85028]">
                <Wallet size={20} />
              </div>
            </div>
            <h2 className="mt-5 text-lg font-semibold text-[#252525]">
              Your accounts
            </h2>
            <p className="mt-1 text-sm text-[#77736F]">
              Manage your financial accounts.
            </p>
          </div>

          <div className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
            <div className="flex items-center justify-between">
              <p className="text-sm text-[#77736F]">Security</p>
              <div className="rounded-xl bg-[#EAF4EE] p-3 text-[#398365]">
                <ShieldCheck size={20} />
              </div>
            </div>
            <h2 className="mt-5 text-lg font-semibold text-[#252525]">
              Protected access
            </h2>
            <p className="mt-1 text-sm text-[#77736F]">
              Your session is authenticated.
            </p>
          </div>
        </section>

        <AnalyticsSnapshot />

        <section className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
          <div className="border-b border-[#E5E3DF] pb-5">
            <h2 className="text-lg font-semibold text-[#252525]">
              Profile information
            </h2>
            <p className="mt-1 text-sm text-[#77736F]">
              Your registered account details.
            </p>
          </div>

          <div className="grid gap-6 pt-6 sm:grid-cols-2">
            <div className="flex items-start gap-3">
              <UserRound size={19} className="mt-0.5 text-[#E85028]" />
              <div>
                <p className="text-xs text-[#77736F]">Full name</p>
                <p className="mt-1 text-sm font-medium text-[#252525]">
                  {user?.full_name || 'Not available'}
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3">
              <Mail size={19} className="mt-0.5 text-[#E85028]" />
              <div>
                <p className="text-xs text-[#77736F]">Email address</p>
                <p className="mt-1 text-sm font-medium text-[#252525]">
                  {user?.email || 'Not available'}
                </p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </AppLayout>
  )
}

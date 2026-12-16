import { useEffect, useState } from 'react'
import { ArrowDownLeft, ArrowUpRight, ChartNoAxesCombined } from 'lucide-react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../lib/api-error'
import { formatAnalyticsCurrency } from '../../lib/analytics'
import { getAnalyticsOverview } from '../../services/analytics.service'

function SnapshotMetric({ label, value, icon: Icon, currency }) {
    return (
        <div className="rounded-xl bg-[#F7F6F4] p-4">
            <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-[#77736F]">{label}</p>
                <Icon size={16} className="shrink-0 text-[#E85028]" />
            </div>
            <p className="mt-2 text-lg font-semibold text-[#252525]">
                {formatAnalyticsCurrency(value, currency)}
            </p>
        </div>
    )
}

export default function AnalyticsSnapshot() {
    const [overview, setOverview] = useState(null)
    const [error, setError] = useState('')
    const [loading, setLoading] = useState(true)
    const [requestNumber, setRequestNumber] = useState(0)

    useEffect(() => {
        let active = true
        getAnalyticsOverview()
            .then((data) => {
                if (active) setOverview(data)
            })
            .catch((requestError) => {
                if (active) setError(getApiErrorMessage(requestError))
            })
            .finally(() => {
                if (active) setLoading(false)
            })

        return () => {
            active = false
        }
    }, [requestNumber])

    return (
        <section className="rounded-2xl border border-[#E5E3DF] bg-white p-6 shadow-[var(--shadow-card)]">
            <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                    <p className="text-sm font-medium text-[#E85028]">LAST 30 DAYS</p>
                    <h2 className="mt-2 text-lg font-semibold text-[#252525]">
                        Money movement
                    </h2>
                    <p className="mt-1 text-sm text-[#77736F]">
                        Transfers are separate; reversals offset the period in which they are posted.
                    </p>
                </div>
                <Link
                    to="/analytics"
                    className="inline-flex items-center gap-2 rounded-xl border border-[#E5E3DF] px-4 py-2.5 text-sm font-medium text-[#252525] transition hover:border-[#E85028]"
                >
                    <ChartNoAxesCombined size={17} />
                    View analytics
                </Link>
            </div>

            {loading ? (
                <p className="mt-5 text-sm text-[#77736F]" role="status">
                    Loading your analytics...
                </p>
            ) : error ? (
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-red-50 p-4 text-sm text-red-700">
                    <p role="alert">{error}</p>
                    <button
                        type="button"
                        onClick={() => {
                            setLoading(true)
                            setError('')
                            setRequestNumber((number) => number + 1)
                        }}
                        className="font-medium underline"
                    >
                        Retry
                    </button>
                </div>
            ) : !overview?.summary?.length ? (
                <p className="mt-5 rounded-xl bg-[#F7F6F4] p-4 text-sm text-[#77736F]">
                    Create an account and post a transaction to see your money movement.
                </p>
            ) : (
                <div className="mt-5 space-y-4">
                    {overview.summary.map((summary) => (
                        <div
                            key={summary.currency}
                            className="grid gap-3 sm:grid-cols-3"
                        >
                            <SnapshotMetric
                                label="Money in"
                                value={summary.current.money_in}
                                icon={ArrowDownLeft}
                                currency={summary.currency}
                            />
                            <SnapshotMetric
                                label="Money out"
                                value={summary.current.money_out}
                                icon={ArrowUpRight}
                                currency={summary.currency}
                            />
                            <SnapshotMetric
                                label="Net movement"
                                value={summary.current.net_movement}
                                icon={ChartNoAxesCombined}
                                currency={summary.currency}
                            />
                        </div>
                    ))}
                </div>
            )}
        </section>
    )
}

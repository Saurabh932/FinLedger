import { useEffect, useMemo, useState } from 'react'
import { ArrowDownLeft, ArrowUpRight, ChartNoAxesCombined } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import AppLayout from '../components/layout/AppLayout'
import { getApiErrorMessage } from '../lib/api-error'
import {
    formatAnalyticsCurrency,
    getAnalyticsDate,
    formatAnalyticsDate,
    formatAnalyticsDateTime,
    getDefaultAnalyticsRange,
} from '../lib/analytics'
import { getAccounts } from '../services/account.service'
import { getAnalyticsOverview } from '../services/analytics.service'

const inputClass =
    'mt-2 w-full rounded-xl border border-[#E5E3DF] bg-white px-4 py-3 text-sm text-[#252525] outline-none focus:border-[#E85028]'

const buttonClass =
    'inline-flex items-center justify-center rounded-xl bg-[#E85028] px-5 py-3 text-sm font-medium text-white transition hover:bg-[#C94320] disabled:cursor-not-allowed disabled:opacity-50'

function initialFilters(params) {
    const defaults = getDefaultAnalyticsRange()
    return {
        date_from: params.get('date_from') || defaults.date_from,
        date_to: params.get('date_to') || defaults.date_to,
        account_id: params.get('account_id') || '',
        interval: params.get('interval') === 'month' ? 'month' : 'week',
    }
}

function ChangeLabel({ amount, percent, currency }) {
    return (
        <p className="mt-2 text-xs text-[#77736F]">
            {formatAnalyticsCurrency(amount, currency)} vs previous period
            {percent === null ? ' · No prior baseline' : ` · ${percent}%`}
        </p>
    )
}

function MetricCard({ label, value, change, icon: Icon, currency }) {
    return (
        <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
            <div className="flex items-center justify-between gap-3">
                <p className="text-sm text-[#77736F]">{label}</p>
                <span className="rounded-xl bg-[#FCECE7] p-3 text-[#E85028]">
                    <Icon size={18} />
                </span>
            </div>
            <p className="mt-4 text-2xl font-semibold text-[#252525]">
                {formatAnalyticsCurrency(value, currency)}
            </p>
            <ChangeLabel
                amount={change.amount}
                percent={change.percent}
                currency={currency}
            />
        </article>
    )
}

function TrendChart({ points, currency, interval }) {
    const maxValue = Math.max(
        0,
        ...points.flatMap((point) => [
            Number(point.money_in),
            Number(point.money_out),
        ]),
    )

    return (
        <div
            role="img"
            aria-label={`${interval} money in and money out trend for ${currency}`}
            className="mt-5 overflow-x-auto"
        >
            <div className="flex min-w-full items-end gap-3 pb-2" style={{ minWidth: `${Math.max(points.length * 76, 360)}px` }}>
                {points.map((point) => {
                    const moneyIn = Number(point.money_in)
                    const moneyOut = Number(point.money_out)
                    const inHeight = maxValue ? Math.max((moneyIn / maxValue) * 100, moneyIn ? 4 : 0) : 0
                    const outHeight = maxValue ? Math.max((moneyOut / maxValue) * 100, moneyOut ? 4 : 0) : 0

                    return (
                        <div key={point.bucket_start} className="flex min-w-0 flex-1 flex-col items-center gap-2">
                            <div className="flex h-36 w-full items-end justify-center gap-1 border-b border-[#E5E3DF] px-1">
                                <div
                                    title={`Money in: ${formatAnalyticsCurrency(point.money_in, currency)}`}
                                    className="w-4 rounded-t bg-[#398365]"
                                    style={{ height: `${inHeight}%` }}
                                />
                                <div
                                    title={`Money out: ${formatAnalyticsCurrency(point.money_out, currency)}`}
                                    className="w-4 rounded-t bg-[#E85028]"
                                    style={{ height: `${outHeight}%` }}
                                />
                            </div>
                            <span className="whitespace-nowrap text-[11px] text-[#77736F]">
                                {formatAnalyticsDate(point.bucket_start)}
                            </span>
                        </div>
                    )
                })}
            </div>
            <div className="mt-3 flex gap-5 text-xs text-[#77736F]">
                <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-full bg-[#398365]" />Money in</span>
                <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-full bg-[#E85028]" />Money out</span>
            </div>
        </div>
    )
}

function Distribution({ items, currency, dateFrom, dateTo, accountId }) {
    const total = items.reduce((sum, item) => sum + Number(item.total_amount), 0)

    if (!items.length) {
        return <p className="mt-5 text-sm text-[#77736F]">No transactions in this period.</p>
    }

    return (
        <div className="mt-5 space-y-4">
            {items.map((item) => {
                const percent = total ? (Number(item.total_amount) / total) * 100 : 0
                const params = new URLSearchParams({
                    date_from: dateFrom,
                    date_to: dateTo,
                    transaction_type: item.transaction_type,
                })
                if (accountId) params.set('account_id', accountId)

                return (
                    <Link
                        key={item.transaction_type}
                        to={`/transactions?${params.toString()}`}
                        className="block rounded-xl p-2 transition hover:bg-[#F7F6F4]"
                    >
                        <div className="flex items-center justify-between gap-3 text-sm">
                            <span className="font-medium capitalize text-[#252525]">
                                {item.transaction_type}
                            </span>
                            <span className="text-right text-[#77736F]">
                                {item.transaction_count} · {formatAnalyticsCurrency(item.total_amount, currency)}
                            </span>
                        </div>
                        <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#F0EEEB]">
                            <div
                                className="h-full rounded-full bg-[#E85028]"
                                style={{ width: `${percent}%` }}
                            />
                        </div>
                    </Link>
                )
            })}
        </div>
    )
}

function LargestTransactions({ items, accountId }) {
    if (!items.length) {
        return <p className="mt-5 text-sm text-[#77736F]">No transactions in this period.</p>
    }

    return (
        <div className="mt-4 divide-y divide-[#F0EEEB]">
            {items.map((item) => {
                const transactionDate = getAnalyticsDate(item.created_at)
                const params = new URLSearchParams({
                    date_from: transactionDate,
                    date_to: transactionDate,
                    transaction_type: item.transaction_type,
                })
                if (accountId) params.set('account_id', accountId)

                return (
                    <Link
                        key={item.id}
                        to={`/transactions?${params.toString()}`}
                        className="flex flex-wrap items-center justify-between gap-3 py-4 transition hover:bg-[#FAF9F7]"
                    >
                        <div className="min-w-0">
                            <p className="truncate text-sm font-medium capitalize text-[#252525]">
                                {item.transaction_type}
                                {item.description ? ` · ${item.description}` : ''}
                            </p>
                            <p className="mt-1 text-xs text-[#77736F]">
                                {item.reference} · {formatAnalyticsDateTime(item.created_at)}
                            </p>
                        </div>
                        <p className="shrink-0 text-sm font-semibold text-[#252525]">
                            {formatAnalyticsCurrency(item.amount, item.currency)}
                        </p>
                    </Link>
                )
            })}
        </div>
    )
}

export default function Analytics() {
    const [searchParams, setSearchParams] = useSearchParams()
    const [filters, setFilters] = useState(() => initialFilters(searchParams))
    const [appliedFilters, setAppliedFilters] = useState(() => initialFilters(searchParams))
    const [accounts, setAccounts] = useState([])
    const [overview, setOverview] = useState(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [accountsError, setAccountsError] = useState('')

    useEffect(() => {
        let active = true
        getAccounts(true)
            .then((data) => {
                if (active) setAccounts(data)
            })
            .catch((requestError) => {
                if (active) setAccountsError(getApiErrorMessage(requestError))
            })

        return () => {
            active = false
        }
    }, [])

    useEffect(() => {
        const controller = new AbortController()
        getAnalyticsOverview(
            {
                date_from: appliedFilters.date_from,
                date_to: appliedFilters.date_to,
                interval: appliedFilters.interval,
                ...(appliedFilters.account_id && { account_id: appliedFilters.account_id }),
            },
            { signal: controller.signal },
        )
            .then((data) => setOverview(data))
            .catch((requestError) => {
                if (requestError.name !== 'CanceledError') {
                    setError(getApiErrorMessage(requestError))
                }
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false)
            })

        return () => controller.abort()
    }, [appliedFilters])

    const grouped = useMemo(() => {
        if (!overview) return []
        return overview.summary.map((summary) => ({
            ...summary,
            trends: overview.trends.filter((point) => point.currency === summary.currency),
            distribution: overview.type_distribution.filter(
                (item) => item.currency === summary.currency,
            ),
            largest: overview.largest_transactions.filter(
                (item) => item.currency === summary.currency,
            ),
        }))
    }, [overview])

    const updateFilter = (event) => {
        const { name, value } = event.target
        setFilters((current) => ({ ...current, [name]: value }))
    }

    const applyFilters = (event) => {
        event.preventDefault()
        if (filters.date_from > filters.date_to) {
            setError('The start date must be on or before the end date.')
            return
        }
        setLoading(true)
        setError('')
        setOverview(null)

        const params = new URLSearchParams({
            date_from: filters.date_from,
            date_to: filters.date_to,
            interval: filters.interval,
        })
        if (filters.account_id) params.set('account_id', filters.account_id)
        setSearchParams(params)
        setAppliedFilters({ ...filters })
    }

    return (
        <AppLayout>
            <div className="mx-auto max-w-7xl space-y-7">
                <header>
                    <p className="text-sm font-medium text-[#E85028]">FINANCIAL INSIGHTS</p>
                    <h1 className="mt-2 text-2xl font-semibold text-[#252525] md:text-3xl">
                        Spending analytics
                    </h1>
                    <p className="mt-2 text-sm text-[#77736F]">
                        Review posted money movement. Transfers are separate, and reversals offset the period in which they are posted.
                    </p>
                </header>

                <form
                    onSubmit={applyFilters}
                    className="grid gap-4 rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)] sm:grid-cols-2 lg:grid-cols-5 lg:items-end"
                >
                    <label className="text-sm font-medium text-[#252525]">
                        From
                        <input
                            type="date"
                            name="date_from"
                            required
                            value={filters.date_from}
                            onChange={updateFilter}
                            className={inputClass}
                        />
                    </label>
                    <label className="text-sm font-medium text-[#252525]">
                        To
                        <input
                            type="date"
                            name="date_to"
                            required
                            value={filters.date_to}
                            onChange={updateFilter}
                            className={inputClass}
                        />
                    </label>
                    <label className="text-sm font-medium text-[#252525]">
                        Account
                        <select
                            name="account_id"
                            value={filters.account_id}
                            onChange={updateFilter}
                            className={inputClass}
                        >
                            <option value="">All accounts</option>
                            {accounts.map((account) => (
                                <option key={account.id} value={account.id}>
                                    {account.account_name || account.account_type} · {account.account_number}
                                </option>
                            ))}
                        </select>
                    </label>
                    <label className="text-sm font-medium text-[#252525]">
                        Trend interval
                        <select
                            name="interval"
                            value={filters.interval}
                            onChange={updateFilter}
                            className={inputClass}
                        >
                            <option value="week">Weekly</option>
                            <option value="month">Monthly</option>
                        </select>
                    </label>
                    <button type="submit" className={buttonClass} disabled={loading}>
                        Apply filters
                    </button>
                </form>

                {accountsError && (
                    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                        Could not load account filters: {accountsError}
                    </div>
                )}
                {error && (
                    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                        {error}
                    </div>
                )}

                {loading ? (
                    <div role="status" className="rounded-2xl border border-[#E5E3DF] bg-white p-10 text-center text-sm text-[#77736F]">
                        Loading analytics...
                    </div>
                ) : overview && !grouped.length ? (
                    <div className="rounded-2xl border border-[#E5E3DF] bg-white p-10 text-center">
                        <ChartNoAxesCombined className="mx-auto text-[#B8B4AE]" size={30} />
                        <p className="mt-3 text-sm font-medium text-[#252525]">
                            No accounts are available for analytics
                        </p>
                        <p className="mt-1 text-sm text-[#77736F]">
                            Create an account to see currency-based summaries.
                        </p>
                    </div>
                ) : overview && (
                    <div className="space-y-7">
                        <p className="text-xs text-[#77736F]">
                            Comparing {formatAnalyticsDate(overview.date_from)}–{formatAnalyticsDate(overview.date_to)}
                            {' '}with {formatAnalyticsDate(overview.previous_date_from)}–{formatAnalyticsDate(overview.previous_date_to)}
                            {' '}· Dates in {overview.timezone}
                        </p>

                        {grouped.map((group) => (
                            <section key={group.currency} className="space-y-5">
                                <h2 className="text-lg font-semibold text-[#252525]">
                                    {group.currency}
                                </h2>
                                <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                                    <MetricCard
                                        label="Money in"
                                        value={group.current.money_in}
                                        change={{
                                            amount: group.change.money_in,
                                            percent: group.change.money_in_percent,
                                        }}
                                        icon={ArrowDownLeft}
                                        currency={group.currency}
                                    />
                                    <MetricCard
                                        label="Money out"
                                        value={group.current.money_out}
                                        change={{
                                            amount: group.change.money_out,
                                            percent: group.change.money_out_percent,
                                        }}
                                        icon={ArrowUpRight}
                                        currency={group.currency}
                                    />
                                    <MetricCard
                                        label="Net movement"
                                        value={group.current.net_movement}
                                        change={{
                                            amount: group.change.net_movement,
                                            percent: group.change.net_movement_percent,
                                        }}
                                        icon={ChartNoAxesCombined}
                                        currency={group.currency}
                                    />
                                    <MetricCard
                                        label="Net transfer volume"
                                        value={group.current.transfer_volume}
                                        change={{
                                            amount: group.change.transfer_volume,
                                            percent: group.change.transfer_volume_percent,
                                        }}
                                        icon={ArrowDownLeft}
                                        currency={group.currency}
                                    />
                                </div>

                                {group.current.transfer_in !== null && (
                                    <p className="text-xs text-[#77736F]">
                                        For this account: transfers in {formatAnalyticsCurrency(group.current.transfer_in, group.currency)}
                                        {' '}· transfers out {formatAnalyticsCurrency(group.current.transfer_out, group.currency)}
                                    </p>
                                )}

                                <div className="grid gap-5 xl:grid-cols-2">
                                    <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
                                        <h3 className="font-semibold text-[#252525]">
                                            Money movement over time
                                        </h3>
                                        <TrendChart
                                            points={group.trends}
                                            currency={group.currency}
                                            interval={overview.interval}
                                        />
                                    </article>
                                    <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
                                        <h3 className="font-semibold text-[#252525]">
                                            Transaction type distribution
                                        </h3>
                                        <Distribution
                                            items={group.distribution}
                                            currency={group.currency}
                                            dateFrom={overview.date_from}
                                            dateTo={overview.date_to}
                                            accountId={overview.account_id}
                                        />
                                    </article>
                                </div>

                                <article className="rounded-2xl border border-[#E5E3DF] bg-white p-5 shadow-[var(--shadow-card)]">
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <div>
                                            <h3 className="font-semibold text-[#252525]">Largest transactions</h3>
                                            <p className="mt-1 text-xs text-[#77736F]">Up to five transactions in this currency.</p>
                                        </div>
                                        <Link
                                            to={`/transactions?${new URLSearchParams({
                                                date_from: overview.date_from,
                                                date_to: overview.date_to,
                                                ...(overview.account_id && { account_id: overview.account_id }),
                                            }).toString()}`}
                                            className="text-sm font-medium text-[#E85028] hover:underline"
                                        >
                                            View filtered history
                                        </Link>
                                    </div>
                                    <LargestTransactions
                                        items={group.largest}
                                        accountId={overview.account_id}
                                    />
                                </article>
                            </section>
                        ))}
                    </div>
                )}
            </div>
        </AppLayout>
    )
}

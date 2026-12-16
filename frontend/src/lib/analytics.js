const IST_DATE_FORMATTER = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
})

export function getTodayInAnalyticsTimezone() {
    const parts = IST_DATE_FORMATTER.formatToParts(new Date())
    const part = (type) => parts.find((item) => item.type === type)?.value
    return `${part('year')}-${part('month')}-${part('day')}`
}

export function getDefaultAnalyticsRange() {
    const dateTo = getTodayInAnalyticsTimezone()
    const dateFromValue = new Date(`${dateTo}T00:00:00.000Z`)
    dateFromValue.setUTCDate(dateFromValue.getUTCDate() - 29)

    return {
        date_from: dateFromValue.toISOString().slice(0, 10),
        date_to: dateTo,
    }
}

export function formatAnalyticsCurrency(value, currency) {
    const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(String(value ?? '0'))
    if (!match) {
        throw new TypeError('Expected a decimal analytics amount')
    }

    const [, sign, whole, fraction = ''] = match
    const groupedWhole = BigInt(whole).toLocaleString('en-IN')
    const currencyParts = new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).formatToParts(0)
    const symbol = currencyParts.find((part) => part.type === 'currency')?.value

    return `${sign}${symbol || currency}${groupedWhole}.${fraction.padEnd(2, '0').slice(0, 2)}`
}

export function formatAnalyticsDate(value) {
    return new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata',
        dateStyle: 'medium',
    }).format(new Date(`${value}T00:00:00+05:30`))
}

export function getAnalyticsDate(value) {
    const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Kolkata',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
    }).formatToParts(new Date(value))
    const part = (type) => parts.find((item) => item.type === type)?.value
    return `${part('year')}-${part('month')}-${part('day')}`
}

export function formatAnalyticsDateTime(value) {
    return new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata',
        dateStyle: 'medium',
        timeStyle: 'short',
    }).format(new Date(value))
}

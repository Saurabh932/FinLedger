import assert from 'node:assert/strict'
import test from 'node:test'
import {
    formatAnalyticsCurrency,
    getDefaultAnalyticsRange,
    getTodayInAnalyticsTimezone,
} from '../src/lib/analytics.js'

test('formats large decimal analytics amounts without floating-point rounding', () => {
    assert.equal(
        formatAnalyticsCurrency('1234567890123.45', 'INR'),
        '₹12,34,56,78,90,123.45',
    )
    assert.equal(formatAnalyticsCurrency('-125.5', 'INR'), '-₹125.50')
})

test('rejects analytics amounts with unsupported precision', () => {
    assert.throws(
        () => formatAnalyticsCurrency('125.678', 'INR'),
        TypeError,
    )
})

test('defaults to the most recent 30 calendar days in the analytics timezone', () => {
    const range = getDefaultAnalyticsRange()
    const start = new Date(`${range.date_from}T00:00:00.000Z`)
    const end = new Date(`${range.date_to}T00:00:00.000Z`)

    assert.equal(range.date_to, getTodayInAnalyticsTimezone())
    assert.equal((end - start) / 86_400_000, 29)
})

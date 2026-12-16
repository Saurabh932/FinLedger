export function formatMoney(value) {
    const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(String(value ?? '0'))
    if (!match) {
        throw new TypeError('Expected a decimal amount with at most two fraction digits')
    }

    const [, sign, whole, fraction = ''] = match
    const groupedWhole = BigInt(whole).toLocaleString('en-IN')
    return `₹${sign}${groupedWhole}.${fraction.padEnd(2, '0')}`
}

export function isZeroMoney(value) {
    return /^0+(?:\.0{1,2})?$/.test(String(value ?? ''))
}

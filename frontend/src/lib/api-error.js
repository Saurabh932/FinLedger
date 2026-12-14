const statusMessages = {
    400: 'The transaction request is invalid. Check the amount and account details.',
    401: 'Your session has expired. Sign in again.',
    403: 'You are not allowed to perform this action.',
    404: 'The selected account or transaction could not be found.',
    409: 'The transaction conflicts with the current account state.',
    422: 'Some transaction fields are invalid. Review them and try again.',
    500: 'The server could not complete the transaction. Please try again.',
    503: 'The ledger is temporarily unavailable. Please try again later.',
    504: 'The request timed out. Please try again.',
}

const formatValidationErrors = (details) =>
    details
        .map((item) => {
            if (typeof item === 'string') return item
            if (!item || typeof item !== 'object') return ''

            const message =
                typeof item.msg === 'string'
                    ? item.msg
                    : typeof item.message === 'string'
                        ? item.message
                        : ''
            const location = Array.isArray(item.loc)
                ? item.loc.filter((part) => part !== 'body').join('.')
                : ''

            if (!message) return ''
            return location ? `${location}: ${message}` : message
        })
        .filter(Boolean)
        .join('; ')

export const getApiErrorMessage = (error) => {
    const response = error?.response
    const detail = response?.data?.detail

    if (typeof detail === 'string' && detail.trim()) {
        if (detail.toLowerCase().includes('insufficient')) {
            return 'Insufficient balance in the selected account. Choose an amount no greater than the available balance.'
        }
        return detail
    }

    if (Array.isArray(detail)) {
        const validationMessage = formatValidationErrors(detail)
        if (validationMessage) return validationMessage
    }

    if (!response) {
        if (error?.code === 'ECONNABORTED') {
            return 'The request timed out. Please try again.'
        }
        if (error?.request) {
            return 'Unable to reach the server. Check your connection and try again.'
        }
        return error?.message || 'Something went wrong. Please try again.'
    }

    return (
        statusMessages[response.status] ||
        'Something went wrong. Please try again.'
    )
}

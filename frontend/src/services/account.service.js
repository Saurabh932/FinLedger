import api from '../lib/api'

export const getAccounts = async (includeClosed = false) => {
    const response = await api.get('/accounts', {
        params: { include_closed: includeClosed },
    })
    return response.data
}

export const getAccount = async (accountId) => {
    const response = await api.get(`/accounts/${accountId}`)
    return response.data
}

export const createAccount = async (payload) => {
    const response = await api.post('/accounts', payload)
    return response.data
}

export const updateAccount = async (accountId, payload) => {
    const response = await api.patch(`/accounts/${accountId}`, payload)
    return response.data
}

export const closeAccount = async (accountId, reason) => {
    const response = await api.patch(`/accounts/${accountId}/close`, { reason })
    return response.data
}

export const getAccountActivity = async (accountId, page = 1) => {
    const response = await api.get('/transactions/history', {
        params: { account_id: accountId, page, page_size: 10 },
    })
    return response.data
}

export const downloadAccountStatement = async (accountId, params = {}) => {
    const response = await api.get(
        `/accounts/${accountId}/statement.pdf`,
        { params, responseType: 'blob' },
    )
    return response.data
}

export const createStatementExport = async (
    accountId,
    payload,
    idempotencyKey,
) => {
    const response = await api.post(
        `/accounts/${accountId}/statement-exports`,
        payload,
        { headers: { 'Idempotency-Key': idempotencyKey } },
    )
    return response.data
}

export const getStatementExports = async (accountId) => {
    const response = await api.get(
        `/accounts/${accountId}/statement-exports`,
    )
    return response.data
}

export const getStatementExport = async (accountId, jobId) => {
    const response = await api.get(
        `/accounts/${accountId}/statement-exports/${jobId}`,
    )
    return response.data
}

export const downloadStatementExport = async (accountId, jobId) => {
    const response = await api.get(
        `/accounts/${accountId}/statement-exports/${jobId}/download`,
        { responseType: 'blob' },
    )
    return response.data
}
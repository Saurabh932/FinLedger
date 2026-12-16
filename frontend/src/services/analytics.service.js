import api from '../lib/api'

export const getAnalyticsOverview = async (params = {}, options = {}) => {
    const response = await api.get('/analytics/overview', {
        params,
        ...options,
    })
    return response.data
}

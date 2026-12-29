const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const ADMIN_TOKEN_KEY = 'cleo_admin_token';

const getStoredAdminToken = () => {
    try {
        return sessionStorage.getItem(ADMIN_TOKEN_KEY) || '';
    } catch {
        return '';
    }
};

const setStoredAdminToken = (token) => {
    try {
        if (token && token.trim()) {
            sessionStorage.setItem(ADMIN_TOKEN_KEY, token.trim());
        } else {
            sessionStorage.removeItem(ADMIN_TOKEN_KEY);
        }
    } catch {
        // Ignore storage restrictions
    }
};

const clearStoredAdminToken = () => {
    try {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY);
    } catch {
        // Ignore storage restrictions
    }
};

const authHeaders = (extraHeaders = {}, tokenOverride = null) => {
    const token = tokenOverride !== null ? tokenOverride : getStoredAdminToken();
    const headers = { ...extraHeaders };
    if (token && token.trim()) {
        headers['X-Admin-Token'] = token.trim();
    }
    return headers;
};

async function parseApiResponse(response, { clearOnAuthError = false } = {}) {
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        if (clearOnAuthError && (response.status === 401 || response.status === 403)) {
            clearStoredAdminToken();
        }
        const err = new Error(data.detail || data.message || `Error del servidor (${response.status})`);
        err.status = response.status;
        throw err;
    }
    return data;
}

export const chatService = {
    getAdminToken: getStoredAdminToken,
    setAdminToken: setStoredAdminToken,
    clearAdminToken: clearStoredAdminToken,

    async verifyAdminToken(token) {
        const response = await fetch(`${BASE_URL}/admin/verify`, {
            method: 'GET',
            headers: authHeaders({}, token)
        });
        return parseApiResponse(response);
    },

    async sendMessage(query, timeoutMs = 20000) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        try {
            const response = await fetch(`${BASE_URL}/chat?query=${encodeURIComponent(query)}`, {
                signal: controller.signal
            });
            return await parseApiResponse(response);
        } finally {
            clearTimeout(timer);
        }
    },

    async uploadInventory(file) {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch(`${BASE_URL}/upload-inventory`, {
            method: 'POST',
            body: formData
        });
        return parseApiResponse(response);
    },

    async uploadSpec(file) {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch(`${BASE_URL}/upload-spec`, {
            method: 'POST',
            headers: authHeaders(),
            body: formData
        });
        return parseApiResponse(response, { clearOnAuthError: true });
    },

    async getKnowledge() {
        const response = await fetch(`${BASE_URL}/knowledge`);
        return parseApiResponse(response);
    },

    async getSpecsList() {
        const response = await fetch(`${BASE_URL}/specs-list`);
        return parseApiResponse(response);
    },

    async getSpecsMapping() {
        const response = await fetch(`${BASE_URL}/specs-mapping`);
        return parseApiResponse(response);
    },

    async getInventoryMetadata() {
        const response = await fetch(`${BASE_URL}/inventory-metadata`);
        return parseApiResponse(response);
    },

    async getAllProducts() {
        const response = await fetch(`${BASE_URL}/all-products`);
        return parseApiResponse(response);
    },

    async getQuotas() {
        const response = await fetch(`${BASE_URL}/quotas`);
        return parseApiResponse(response);
    },

    async uploadQuotas(file) {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch(`${BASE_URL}/upload-quotas`, {
            method: 'POST',
            headers: authHeaders(),
            body: formData
        });
        return parseApiResponse(response, { clearOnAuthError: true });
    },

    async findProduct(material) {
        const response = await fetch(`${BASE_URL}/find-product?material=${encodeURIComponent(material)}`);
        return parseApiResponse(response);
    },

    async generateTip(model, specs) {
        const response = await fetch(`${BASE_URL}/generate-tip`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ model, specs })
        });
        return parseApiResponse(response);
    },

    async updateKnowledge(entry) {
        const response = await fetch(`${BASE_URL}/update-knowledge`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify(entry)
        });
        return parseApiResponse(response, { clearOnAuthError: true });
    },

    async applyAutoTips(category, tip) {
        const response = await fetch(`${BASE_URL}/apply-auto-tips`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({ category, tip })
        });
        return parseApiResponse(response, { clearOnAuthError: true });
    },

    async linkSpec(materialId, filename) {
        const response = await fetch(`${BASE_URL}/link-spec`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({ material_id: materialId, filename: filename })
        });
        return parseApiResponse(response, { clearOnAuthError: true });
    },

    getSpecImageUrl(filename) {
        return `${BASE_URL}/specs/${encodeURIComponent(filename)}`;
    }
};

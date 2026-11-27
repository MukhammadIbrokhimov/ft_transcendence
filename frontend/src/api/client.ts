
const API_BASE_URL = "/api";

export class ApiError extends Error {
    status: number;
    data: unknown;

    constructor(status: number, data: unknown) {
        super(`API request failed with status ${status}`);
        this.name = "ApiError";
        this.status = status;
        this.data = data;
    }
}

function getCsrfToken(): string {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
}

async function ensureCsrfToken(): Promise<string> {
    let token = getCsrfToken();

    if (!token) {
        const response = await fetch(`${API_BASE_URL}/auth/csrf`, {
            method: "GET",
            credentials: "include",
        });

        if (!response.ok) {
            throw new ApiError(response.status, null);
        }

        token = getCsrfToken();
    }

    if (!token) {
        throw new Error("CSRF token is missing.");
    }

    return token;
}

type RequestOptions = {
    method?: "GET" | "POST";
    body?: unknown;
};

export async function apiRequest<T>(
    endpoint: string,
    options: RequestOptions = {},
): Promise<T> {
    const method = options.method ?? "GET";
    const headers = new Headers();

    if (options.body !== undefined) {
        headers.set("Content-Type", "application/json");
    }

    if (method === "POST") {
        headers.set("X-CSRFToken", await ensureCsrfToken());
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        method,
        headers,
        credentials: "include",
        body: options.body === undefined
            ? undefined
            : JSON.stringify(options.body),
    });

    if (response.status === 204) {
        return undefined as T;
    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {
        throw new ApiError(response.status, data);
    }

    return data as T;
}

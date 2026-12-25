export async function request(path, { method = "GET", data, binary = false } = {}) {
  const response = await fetch(path, {
    method,
    cache: "no-store",
    ...(data === undefined ? {} : {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = payload.detail;
    const message = Array.isArray(detail) ? detail[0]?.msg : detail;
    const error = new Error(message || "The request failed. Please try again.");
    error.status = response.status;
    throw error;
  }
  return binary ? response : response.json();
}

export function submitOnEnter(event) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    event.currentTarget.form.requestSubmit();
  }
}

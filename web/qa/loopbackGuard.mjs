// Fail-closed guards for QA runners that send dev identity headers or change simulator state. They run before any
// browser launch or network request, so a mistyped or hostile URL can never receive a dev header or a device command.

/** Literal loopback addresses only. A host name such as "localhost" is refused: its resolution is not guaranteed. */
function isLoopbackHost(hostname) {
  if (hostname === "[::1]") return true;
  const parts = hostname.split(".");
  return parts.length === 4 && parts[0] === "127" && parts.every((p) => /^\d{1,3}$/.test(p) && Number(p) <= 255);
}

/**
 * Returns the parsed URL when `value` is a plain http:// URL on a literal loopback address, without user name or
 * password; otherwise throws. The message names the setting, never echoes credentials.
 */
export function requireLoopbackHttpUrl(name, value) {
  let url;
  try {
    url = new URL(value);
  } catch {
    throw new Error(`${name} is not a valid URL`);
  }
  if (url.protocol !== "http:") throw new Error(`${name} must use http:// (got ${url.protocol})`);
  if (url.username !== "" || url.password !== "") throw new Error(`${name} must not contain credentials`);
  if (!isLoopbackHost(url.hostname)) {
    throw new Error(`${name} must be a literal loopback address (127.x.x.x or [::1]), got host ${url.hostname}`);
  }
  return url;
}

/** Validates every named URL or exits with code 2 before the runner does anything else. */
export function guardLoopbackUrlsOrExit(entries) {
  try {
    return Object.fromEntries(Object.entries(entries).map(([name, value]) => [name, requireLoopbackHttpUrl(name, value)]));
  } catch (error) {
    console.error(`REFUSED: ${error.message}. No browser was started and no request was sent.`);
    process.exit(2);
  }
}

/** Ends the process if the whole run exceeds `ms`, so a stuck browser or server can never hang the harness. */
export function startRunWatchdog(ms) {
  const timer = setTimeout(() => {
    console.error(`ABORTED: run exceeded ${ms} ms`);
    process.exit(3);
  }, ms);
  timer.unref();
  return timer;
}

/** Resolves with the promise's value, or rejects after `ms` with a message naming what was awaited. */
export function withTimeout(promise, ms, what) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${what} timed out after ${ms} ms`)), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

/**
 * Lets only requests to `origin` through; any other HTTP request of the browser context is aborted, so dev headers
 * set on the context never leave the local origin. Register before the runner's own routes (later routes win).
 */
export async function confineContextToOrigin(context, origin) {
  await context.route("**/*", (route) => {
    if (new URL(route.request().url()).origin !== origin) return route.abort("blockedbyclient");
    return route.continue();
  });
}

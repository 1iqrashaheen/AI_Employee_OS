import { type NextRequest } from 'next/server';

const uuid = '[0-9a-fA-F-]{36}';
const services = {
  assistant: {
    variable: 'ASSISTANT_API_URL', prefix: '/api/v1', scoped: true,
    get: new RegExp(`^/assistant/chat/${uuid}$`), post: /^\/assistant\/chat$/,
  },
  tasks: {
    variable: 'TASK_MANAGER_API_URL', prefix: '/api/v1', scoped: true,
    get: /^\/tasks\/(reminders|progress)$/, post: /^\/tasks\/from-action-items$/,
  },
  email: {
    variable: 'EMAIL_API_URL', prefix: '', scoped: false,
    get: /^\/health$/, post: /^\/(draft|summarize|classify|drafts(\/[0-9a-f]{10}\/(approve|revoke-approval))?)$/,
  },
  whatsapp: {
    variable: 'WHATSAPP_API_URL', prefix: '', scoped: false,
    get: /^\/$/, post: /^\/chat$/,
  },
  invoices: {
    variable: 'INVOICE_API_URL', prefix: '/api', scoped: false,
    get: /^\/(customers|invoices(\/reminders\/due|\/\d+\/(pdf|qr))?)$/,
    post: /^\/(customers|invoices(\/\d+\/(payments|recurring-next))?)$/,
  },
  meetings: {
    variable: 'MEETING_API_URL', prefix: '', scoped: false,
    get: /^\/$/, post: /^\/meetings\/(summarize|summarize-audio)$/,
  },
  documents: {
    variable: 'DOCUMENT_API_URL', prefix: '/api/v1', scoped: false,
    get: new RegExp(`^/documents(/search|/${uuid}/file)?$`),
    post: new RegExp(`^/documents(/ask|/${uuid}/summary)?$`),
  },
  reports: {
    variable: 'REPORTS_API_URL', prefix: '/api', scoped: true,
    get: /^\/report$/, post: /^$/,
  },
};

function failure(status: number, code: string, message: string) {
  return Response.json({ success: false, code, message }, { status, headers: { 'Cache-Control': 'no-store' } });
}

async function forward(
  request: NextRequest,
  { params }: { params: Promise<{ service: string; segment: string[] }> },
) {
  const { service, segment } = await params;
  const path = '/' + segment.join('/');
  const target = services[service as keyof typeof services];
  if (!Object.hasOwn(services, service) || !target[request.method === 'GET' ? 'get' : 'post'].test(path)) {
    return failure(404, 'MODULE_ROUTE_NOT_FOUND', 'This module action is unavailable.');
  }

  const authorization = request.headers.get('authorization');
  if (!authorization?.startsWith('Bearer ')) {
    return failure(401, 'AUTH_REQUIRED', 'Sign in to your workspace.');
  }

  const config = process.env[target.variable];
  const sharedDocuments = service === 'documents' && !config;
  if (!config && !sharedDocuments) {
    return failure(503, 'MODULE_NOT_CONFIGURED', `Set ${target.variable} on the frontend server to connect this module.`);
  }

  try {
    const backend = (process.env.NEXT_PUBLIC_API_BASE_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '');
    const upstream = new URL(config ?? backend);
    const scoped = target.scoped || sharedDocuments;
    const loopback = ['127.0.0.1', 'localhost', '[::1]'].includes(upstream.hostname);
    const validProtocol = upstream.protocol === 'https:' || (loopback && upstream.protocol === 'http:');
    const localRequest = ['127.0.0.1', 'localhost', '[::1]'].includes(request.nextUrl.hostname);
    const localSandbox = loopback && localRequest && process.env.ENABLE_LOCAL_MODULES === 'true' && !process.env.VERCEL;
    if (!validProtocol || upstream.username || upstream.password || (!scoped && !localSandbox)) {
      return failure(503, 'MODULE_CONFIGURATION_INVALID', 'This standalone module is available only in local testing.');
    }

    const identity = await fetch(`${backend}/auth/me`, {
      headers: { Authorization: authorization }, cache: 'no-store', redirect: 'error',
      signal: AbortSignal.timeout(15_000),
    });
    if (!identity.ok) {
      if (identity.status === 401 || identity.status === 403) {
        return new Response(identity.body, {
          status: identity.status,
          headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
        });
      }
      return failure(502, 'WORKSPACE_BACKEND_UNAVAILABLE', 'The workspace backend could not confirm your sign-in.');
    }

    upstream.pathname = upstream.pathname.replace(/\/$/, '') + (sharedDocuments ? '' : target.prefix) + path;
    upstream.search = request.nextUrl.search;
    const headers = new Headers();
    if (scoped) headers.set('Authorization', authorization);
    const contentType = request.headers.get('content-type');
    if (contentType) headers.set('Content-Type', contentType);
    const result = await fetch(upstream, {
      method: request.method, headers, cache: 'no-store', redirect: 'error',
      body: request.method === 'POST' ? await request.arrayBuffer() : undefined,
      signal: AbortSignal.timeout(120_000),
    });
    const type = result.headers.get('content-type') || '';
    if (!/^application\/(json|pdf|octet-stream)\b|^image\/png\b/.test(type)) {
      if (!result.ok) return failure(502, 'MODULE_RESPONSE_INVALID', 'The module returned an unexpected response.');
      // Serve document originals of any allowed file type as downloads.
      if (service !== 'documents' || !path.endsWith('/file')) {
        return failure(502, 'MODULE_RESPONSE_INVALID', 'The module returned an unexpected response.');
      }
    }

    return new Response(result.body, {
      status: result.status,
      headers: {
        'Content-Type': type.startsWith('application/json') ? 'application/json' : 'application/octet-stream',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
        ...(type.startsWith('application/json') ? {} : { 'Content-Disposition': 'attachment' }),
      },
    });
  } catch {
    return failure(502, 'MODULE_UNAVAILABLE', 'The module could not be reached. Check that its service is running.');
  }
}

export const GET = forward;
export const POST = forward;

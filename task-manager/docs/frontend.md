# Building the Tasks page (for the team frontend)

For Saud's dashboard. The task endpoints now exist, in two places.

| Need | Call | Served by |
|---|---|---|
| List, filter, sort tasks | `GET /api/v1/tasks?status=todo&sort=due_date&limit=100` | shared backend (or this module in backend mode) |
| Create | `POST /api/v1/tasks` `{title, priority, due_date, assignee_id}` | shared backend (or this module) |
| Edit, complete | `PATCH /api/v1/tasks/{id}` e.g. `{"status": "done"}` | shared backend (or this module) |
| Delete | `DELETE /api/v1/tasks/{id}` (members: only their own) | shared backend (or this module) |
| People for the "assign" list | `GET /api/v1/users/directory` (this module: `/api/v1/assignees`) | both |
| **Due soon / overdue reminders** | `GET /api/v1/tasks/reminders` | **this module only** |
| **Progress bar** | `GET /api/v1/tasks/progress` | **this module only** |
| Meeting action items to tasks | `POST /api/v1/tasks/from-action-items` | **this module only** |

The simplest setup is to send **all task calls to this module** running in backend mode: it passes
create/read/edit/delete to the shared backend with your token and adds the three features above.

```bash
TASK_BACKEND_URL=<shared backend>/api/v1 \
TASK_CORS_ORIGINS=<address of the frontend> \
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

`TASK_CORS_ORIGINS` is only needed if the frontend is not on `http://localhost:3000` or `http://localhost:5173`.

## Example

Same envelope and token as the rest of the frontend (`Authorization: Bearer <access_token>`).

```ts
const TASKS_URL = process.env.NEXT_PUBLIC_TASKS_API_URL ?? "http://127.0.0.1:8001/api/v1";

async function tasksGet<T>(path: string, accessToken: string): Promise<T> {
  const res = await fetch(TASKS_URL + path, { headers: { Authorization: `Bearer ${accessToken}` } });
  const body = await res.json();
  if (!res.ok || !body.success) throw new Error(body.message ?? "Request failed");
  return body.data as T;
}

const reminders = await tasksGet<{ reminder_type: "overdue" | "due_soon" | "reminder"; message: string;
                                   task: { id: string; title: string } }[]>("/tasks/reminders", token);
const progress = await tasksGet<{ total: number; completed_percent: number; overdue: number; due_soon: number }>(
  "/tasks/progress", token);
```

This TypeScript is an example only; it has not been run inside the dashboard.

## Things to watch

- Dates must be sent with a time zone: `new Date(value).toISOString()` is right.
- `sort=priority` is low first; use `sort=-priority` for urgent first.
- The assignee's name is `task.assignee.full_name` (may be `null`).
- The web page in this module (`app/static/index.html`) shows every call in use.

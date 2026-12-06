'use client';

import { useState, type FormEvent } from 'react';
import { apiRequest } from '@/lib/api';
import { Button, data, download, Feedback, formData, isoDate, json, modulePath, Panel, Rows, useAction, value } from './shared';

type Customer = { id: string; name: string; organization?: string; email?: string; phone?: string };
type Assignee = { id: string; full_name: string };
type Task = {
  id: string; title: string; status: string; priority: string; due_date: string | null;
  customer?: { name: string } | null; assignee?: { full_name: string } | null;
};
type Progress = { total: number; completed_percent: number; overdue: number; due_soon: number };

export function Tasks({ automation = false }: { automation?: boolean }) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [assignees, setAssignees] = useState<Assignee[]>([]);
  const [reminders, setReminders] = useState<{ message: string; task: Task }[] | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const action = useAction();
  const extras = useAction();

  async function loadTasks() {
    if (automation) {
      const records: Task[] = [];
      let pageNumber = 1;
      let pages = 1;
      do {
        const result = await apiRequest<{data: (Task & {source: string})[]; meta: {total_pages: number}}>(
          `/tasks?limit=100&page=${pageNumber}`
        );
        records.push(...result.data.filter((task) => task.source === 'automation'));
        pages = result.meta.total_pages;
        pageNumber++;
      } while (pageNumber <= pages);
      setTasks(records);
      return;
    }
    const [rows, users, clients] = await Promise.all([
      data<Task[]>('/tasks?limit=100'), data<Assignee[]>('/users/directory?limit=100'), data<Customer[]>('/customers?limit=100'),
    ]);
    setTasks(rows); setAssignees(users); setCustomers(clients);
  }

  function create(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    const element = event.currentTarget;
    void action.run(async () => {
      const task = await data<Task>('/tasks', json({
        title: value(form, 'title'), description: value(form, 'description') || null,
        priority: value(form, 'priority'), due_date: isoDate(value(form, 'due')),
        remind_at: isoDate(value(form, 'remind')), customer_id: value(form, 'customer') || null,
        assignee_id: value(form, 'assignee') || null,
      }));
      setTasks((previous) => [task, ...(previous ?? [])]);
      element.reset();
    }, 'Task created.');
  }

  const states = ['todo', 'in_progress', 'done', 'cancelled'];

  return <>
    <Panel title={automation ? 'Tasks created by automation' : 'Workspace tasks'}>
      {automation && <p>This view shows tasks recorded by actual automations. The invoice-payment trigger on this branch is a standalone simulator and has no connected API action.</p>}
      <Button busy={action.busy} onClick={() => void action.run(loadTasks)}>Load {automation ? 'automation tasks' : 'tasks and assignees'}</Button>
      <Feedback action={action} />
      {tasks && <Rows empty={automation ? 'No automated tasks in this workspace.' : 'No tasks in this workspace.'}
        items={tasks.map((task) => <li key={task.id}>
          <b>{task.title}</b> · {task.priority} · {task.status.replaceAll('_', ' ')}
          {task.due_date && <span> · Due {new Date(task.due_date).toLocaleString()}</span>}
          {task.assignee && <span> · {task.assignee.full_name}</span>}
          {task.customer && <span> · {task.customer.name}</span>}
          {!automation && <label>Update status for {task.title}<select value={task.status} disabled={action.busy}
            onChange={(event) => {
              const status = event.target.value;
              void action.run(async () => {
                const updated = await data<Task>(`/tasks/${task.id}`, json({ status }, 'PATCH'));
                setTasks((previous) => previous?.map((row) => row.id === task.id ? updated : row) ?? []);
              }, 'Task updated.');
            }}>{states.map((state) => <option key={state} value={state}>{state.replaceAll('_', ' ')}</option>)}</select></label>}
        </li>)} />}
    </Panel>
    {!automation && <>
      {tasks && <Panel title="Create a task">
        <form onSubmit={create} className="module-fields">
          <label>Task title<input name="title" required maxLength={200} /></label>
          <label>Description<input name="description" /></label>
          <label>Priority<select name="priority" defaultValue="medium">
            {['low', 'medium', 'high', 'urgent'].map((priority) => <option key={priority}>{priority}</option>)}
          </select></label>
          <label>Due date<input type="datetime-local" name="due" /></label>
          <label>Remind at<input type="datetime-local" name="remind" /></label>
          <label>Assignee<select name="assignee"><option value="">Unassigned</option>
            {assignees.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}
          </select></label>
          <label>Customer<select name="customer"><option value="">No customer</option>
            {customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}
          </select></label>
          <Button busy={action.busy}>Create task</Button>
        </form>
      </Panel>}
      <Panel title="Reminders and progress">
        <Button busy={extras.busy} onClick={() => void extras.run(async () => {
          const [next, overview] = await Promise.all([
            data<{message: string; task: Task}[]>(modulePath('tasks', '/tasks/reminders')),
            data<Progress>(modulePath('tasks', '/tasks/progress')),
          ]);
          setReminders(next); setProgress(overview);
        })}>Load reminders and progress</Button>
        <Feedback action={extras} />
        {progress && <p>{progress.completed_percent}% complete · {progress.total} total · {progress.overdue} overdue · {progress.due_soon} due soon</p>}
        {reminders && <Rows empty="No upcoming or overdue reminders." items={reminders.map((row) => <li key={row.task.id}>{row.message}</li>)} />}
      </Panel>
    </>}
  </>;
}

type LineItem = { description: string; quantity: number; unit_price: number };
const newLine = (): LineItem => ({ description: '', quantity: 1, unit_price: 0 });
const money = (currency: string, amount: number) => `${currency} ${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;

function LineItems({ lines, onChange }: { lines: LineItem[]; onChange: (lines: LineItem[]) => void }) {
  function update(index: number, patch: Partial<LineItem>) {
    onChange(lines.map((line, position) => position === index ? { ...line, ...patch } : line));
  }

  return <fieldset className="module-items">
    <legend>Line items</legend>
    {lines.map((item, index) => <div className="module-fields" key={index}>
      <label>Description<input required value={item.description} onChange={(event) => update(index, { description: event.target.value })} /></label>
      <label>Quantity<input type="number" required min="0.01" step="any" value={item.quantity} onChange={(event) => update(index, { quantity: event.target.valueAsNumber || 0 })} /></label>
      <label>Unit price<input type="number" required min="0" step="0.01" value={item.unit_price} onChange={(event) => update(index, { unit_price: event.target.valueAsNumber || 0 })} /></label>
      {lines.length > 1 && <button className="text-link" type="button" onClick={() => onChange(lines.filter((_, position) => position !== index))}>Remove line</button>}
    </div>)}
    <button type="button" className="text-link" onClick={() => onChange([...lines, newLine()])}>Add line item</button>
  </fieldset>;
}

type Quote = {
  quotation_number: string; company: { name: string; email?: string }; customer: { name: string };
  currency: string; items: LineItem[]; discount: number; tax_rate: number;
};
type Totals = { subtotal: number; discount_amount: number; tax_amount: number; total: number };

export function Quotations() {
  const [lines, setLines] = useState([newLine()]);
  const [result, setResult] = useState<{ quote: Quote; totals: Totals } | null>(null);
  const action = useAction();

  function calculate(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    setResult(null);
    void action.run(async () => {
      const company = await data<{ name: string; email?: string }>('/companies/me');
      const quote: Quote = {
        quotation_number: value(form, 'number') || 'DRAFT', company,
        customer: { name: value(form, 'customer') }, items: lines,
        currency: value(form, 'currency').toUpperCase(), discount: Number(value(form, 'discount')) / 100,
        tax_rate: Number(value(form, 'tax')) / 100,
      };
      const totals = await data<Totals>('/quotations/calculate', json(quote));
      setResult({ quote, totals });
    }, 'Quotation calculated.');
  }

  return <Panel title="Calculate a quotation">
    <form onSubmit={calculate}>
      <div className="module-fields">
        <label>Quotation number<input name="number" placeholder="DRAFT" /></label>
        <label>Customer name<input name="customer" required /></label>
        <label>Currency<input name="currency" required defaultValue="USD" pattern="[A-Za-z]{3}" /></label>
        <label>Discount (%)<input name="discount" type="number" min="0" max="100" step="0.01" defaultValue="0" /></label>
        <label>Tax (%)<input name="tax" type="number" min="0" max="100" step="0.01" defaultValue="0" /></label>
      </div>
      <LineItems lines={lines} onChange={setLines} />
      <Button busy={action.busy}>Calculate quotation</Button>
    </form>
    <Feedback action={action} />
    {result && <div className="module-result">
      <p>Subtotal {money(result.quote.currency, result.totals.subtotal)} · Discount {money(result.quote.currency, result.totals.discount_amount)} · Tax {money(result.quote.currency, result.totals.tax_amount)}</p>
      <p><b>Total {money(result.quote.currency, result.totals.total)}</b></p>
      <Button busy={action.busy} onClick={() => void action.run(() => download('/quotations/pdf', 'quotation.pdf', json(result.quote)), 'Quotation PDF downloaded.')}>Download quotation PDF</Button>
    </div>}
  </Panel>;
}

type InvoiceCustomer = { id: number; name: string; external_customer_id?: string };
type Invoice = {
  id: number; invoice_number: string; customer_name: string; customer_external_id: string | null; status: string; currency: string; due_date: string;
  total_amount: number; balance_due: number; payment_link: string; is_recurring: boolean;
};
type InvoiceReminder = { invoice_id: number; invoice_number: string; subject: string; message_body: string };
const invoicePath = (path: string) => modulePath('invoices', path);

export function Invoices() {
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const [customers, setCustomers] = useState<InvoiceCustomer[]>([]);
  const [crm, setCrm] = useState<Customer[]>([]);
  const [lines, setLines] = useState([newLine()]);
  const [reminders, setReminders] = useState<InvoiceReminder[] | null>(null);
  const action = useAction();

  async function load() {
    const [rows, buyers, workspace] = await Promise.all([
      apiRequest<Invoice[]>(invoicePath('/invoices')),
      apiRequest<InvoiceCustomer[]>(invoicePath('/customers')),
      data<Customer[]>('/customers?limit=100'),
    ]);
    const workspaceIds = new Set(workspace.map((customer) => customer.id));
    setInvoices(rows.filter((invoice) => invoice.customer_external_id && workspaceIds.has(invoice.customer_external_id)));
    setCustomers(buyers.filter((buyer) => buyer.external_customer_id && workspaceIds.has(buyer.external_customer_id)));
    setCrm(workspace);
  }

  function addCustomer(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    const customer = crm.find((row) => row.id === value(form, 'customer'));
    if (!customer) return;
    void action.run(async () => {
      const matches = await apiRequest<InvoiceCustomer[]>(invoicePath(`/customers?search=${encodeURIComponent(customer.id)}`));
      const imported = matches.find((row) => row.external_customer_id === customer.id) ??
        await apiRequest<InvoiceCustomer>(invoicePath('/customers'), json({
          external_customer_id: customer.id, name: customer.name, company: customer.organization,
          email: customer.email, phone: customer.phone,
        }));
      setCustomers((previous) => [...previous.filter((row) => row.id !== imported.id), imported]);
    }, 'CRM customer synced to the local invoice service.');
  }

  function create(event: FormEvent<HTMLFormElement>) {
    const form = formData(event);
    void action.run(async () => {
      const invoice = await apiRequest<Invoice>(invoicePath('/invoices'), json({
        customer_id: Number(value(form, 'customer')), currency: value(form, 'currency').toUpperCase(),
        due_in_days: Number(value(form, 'days')), tax_percent: Number(value(form, 'tax')),
        discount_percent: Number(value(form, 'discount')), items: lines,
        is_recurring: Boolean(value(form, 'recurrence')), recurring_interval: value(form, 'recurrence') || null,
      }));
      setInvoices((previous) => [invoice, ...(previous ?? [])]); setLines([newLine()]);
    }, 'Invoice created.');
  }

  return <>
    <Panel title="Invoice register">
      <p>Invoices here are stored in the local invoice service. Shared billing sync and live payment processing require a separate integration.</p>
      <div className="module-actions">
        <Button busy={action.busy} onClick={() => void action.run(load)}>Load invoices and customers</Button>
        <Button busy={action.busy || !invoices} onClick={() => void action.run(async () => {
          const rows = await apiRequest<InvoiceReminder[]>(invoicePath('/invoices/reminders/due'));
          const invoiceIds = new Set(invoices?.map((invoice) => invoice.id));
          setReminders(rows.filter((reminder) => invoiceIds.has(reminder.invoice_id)));
        })}>Load overdue reminders</Button>
      </div>
      <Feedback action={action} />
      {reminders && <Rows empty="No overdue reminders." items={reminders.map((reminder) => <li key={reminder.invoice_id}><b>{reminder.subject}</b><p className="module-prewrap">{reminder.message_body}</p></li>)} />}
      {invoices && <Rows empty="No invoices yet." items={invoices.map((invoice) => <li key={invoice.id}>
        <b>{invoice.invoice_number} · {invoice.customer_name}</b>
        <p>{invoice.status} · Total {money(invoice.currency, invoice.total_amount)} · Balance {money(invoice.currency, invoice.balance_due)} · Due {invoice.due_date}</p>
        <div className="module-actions">
          <Button busy={action.busy} onClick={() => void action.run(() => download(invoicePath(`/invoices/${invoice.id}/pdf`), `${invoice.invoice_number}.pdf`))}>Download invoice PDF</Button>
          <Button busy={action.busy} onClick={() => void action.run(() => download(invoicePath(`/invoices/${invoice.id}/qr?format=png`), `${invoice.invoice_number}-qr.png`))}>Download QR</Button>
          {invoice.is_recurring && <Button busy={action.busy} onClick={() => void action.run(async () => {
            await apiRequest(invoicePath(`/invoices/${invoice.id}/recurring-next`), json({})); await load();
          }, 'Next invoice created.')}>Generate next invoice</Button>}
        </div>
        {invoice.balance_due > 0 && <form className="module-actions" onSubmit={(event) => {
          const form = formData(event);
          void action.run(async () => {
            const paid = await apiRequest<Invoice>(invoicePath(`/invoices/${invoice.id}/payments`), json({ amount: Number(value(form, 'amount')), payment_method: 'Manual' }));
            setInvoices((previous) => previous?.map((row) => row.id === paid.id ? paid : row) ?? []);
          }, 'Payment recorded in the invoice service.');
        }}>
          <label>Payment amount for {invoice.invoice_number}<input name="amount" type="number" min="0.01" max={invoice.balance_due} step="0.01" required /></label>
          <Button busy={action.busy}>Record payment</Button>
        </form>}
      </li>)} />}
    </Panel>
    {invoices && <Panel title="Create an invoice">
      <form onSubmit={addCustomer} className="module-actions">
        <label>CRM customer<select name="customer" required><option value="">Select a workspace customer</option>
          {crm.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}
        </select></label>
        <Button busy={action.busy}>Sync customer</Button>
      </form>
      <form onSubmit={create}>
        <div className="module-fields">
          <label>Invoice customer<select name="customer" required><option value="">Select an invoice customer</option>
            {customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}
          </select></label>
          <label>Currency<input name="currency" required defaultValue="USD" pattern="[A-Za-z]{3}" /></label>
          <label>Due in days<input name="days" type="number" min="0" max="365" defaultValue="14" required /></label>
          <label>Discount (%)<input name="discount" type="number" min="0" max="100" step="0.01" defaultValue="0" /></label>
          <label>Tax (%)<input name="tax" type="number" min="0" max="100" step="0.01" defaultValue="0" /></label>
          <label>Recurrence<select name="recurrence"><option value="">One time</option>
            {['Weekly', 'Monthly', 'Quarterly', 'Yearly'].map((interval) => <option key={interval}>{interval}</option>)}
          </select></label>
        </div>
        <LineItems lines={lines} onChange={setLines} />
        <Button busy={action.busy}>Create invoice</Button>
      </form>
    </Panel>}
  </>;
}

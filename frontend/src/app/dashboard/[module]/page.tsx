'use client';

import { notFound, useParams } from 'next/navigation';
import DashboardShell from '@/components/DashboardShell';
import { Chat, Email } from '@/components/modules/Communication';
import { Documents, Meetings, Reports } from '@/components/modules/Knowledge';
import { Invoices, Quotations, Tasks } from '@/components/modules/Operations';

const modules = {
  assistant: { title: 'AI Executive Assistant', subtitle: 'Give the assistant an instruction and review its response.', screen: () => <Chat assistant /> },
  email: { title: 'AI Email Assistant', subtitle: 'Draft, summarize, and classify email text.', screen: Email },
  whatsapp: { title: 'WhatsApp Assistant', subtitle: 'Test order and product questions in the sandbox.', screen: () => <Chat assistant={false} /> },
  tasks: { title: 'Tasks', subtitle: 'Assign tasks, set deadlines, and check progress.', screen: Tasks },
  invoices: { title: 'Invoices', subtitle: 'Create invoices and record payments.', screen: Invoices },
  quotations: { title: 'Quotations', subtitle: 'Calculate a quotation and download a PDF.', screen: Quotations },
  meetings: { title: 'Meetings', subtitle: 'Summarize meetings and import action items.', screen: Meetings },
  documents: { title: 'Document Intelligence', subtitle: 'Upload, search, and ask questions about documents.', screen: Documents },
  reports: { title: 'Reports & Analytics', subtitle: 'Review sales, customers, and revenue forecasts.', screen: Reports },
  automation: { title: 'Workflow Automation', subtitle: 'Review automation activity in the shared workspace.', screen: () => <Tasks automation /> },
};

export default function ModulePage() {
  const { module } = useParams<{ module: string }>();
  if (!Object.hasOwn(modules, module)) notFound();
  const { title, subtitle, screen: Screen } = modules[module as keyof typeof modules];
  return <DashboardShell title={title} subtitle={subtitle}><Screen key={module} /></DashboardShell>;
}


'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { apiRequest, type ApiEnvelope } from '@/lib/api';

type CustomerStatus = 'Active' | 'Inactive' | 'Lead';

type Customer = {
  id: string;
  name: string;
  email: string;
  phone: string;
  company: string;
  status: CustomerStatus;
  notes: string;
  createdAt: string;
};

type CustomerStage = 'lead' | 'qualified' | 'proposal' | 'negotiation' | 'won' | 'lost';

type ApiCustomer = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  organization: string | null;
  stage: CustomerStage;
  notes: string | null;
  created_at: string;
};

type CustomerPage = ApiEnvelope<ApiCustomer[]> & { meta: { total_pages: number } };

const statusStages: Record<CustomerStatus, CustomerStage> = {
  Active: 'won',
  Inactive: 'lost',
  Lead: 'lead',
};

function displayCustomer(customer: ApiCustomer): Customer {
  return {
    id: customer.id,
    name: customer.name,
    email: customer.email ?? '',
    phone: customer.phone ?? '',
    company: customer.organization ?? '',
    status: customer.stage === 'lead' ? 'Lead' : customer.stage === 'lost' ? 'Inactive' : 'Active',
    notes: customer.notes ?? '',
    createdAt: customer.created_at,
  };
}

const emptyForm = {
  name: '',
  email: '',
  phone: '',
  company: '',
  status: 'Active' as CustomerStatus,
  notes: '',
};

export default function CRMPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('All');
  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [ready, setReady] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [formError, setFormError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    async function loadCustomers() {
      try {
        const first = await apiRequest<CustomerPage>('/customers?limit=100', {
          signal: controller.signal,
        });
        const rows = [...first.data];

        for (let page = 2; page <= first.meta.total_pages; page++) {
          const next = await apiRequest<CustomerPage>(`/customers?limit=100&page=${page}`, {
            signal: controller.signal,
          });
          rows.push(...next.data);
        }

        if (!controller.signal.aborted) {
          setCustomers(rows.map(displayCustomer));
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setLoadError(error instanceof Error ? error.message : 'Could not load customers.');
        }
      } finally {
        if (!controller.signal.aborted) {
          setReady(true);
        }
      }
    }

    void loadCustomers();
    return () => controller.abort();
  }, []);

  const filteredCustomers = useMemo(() => {
    return customers.filter((customer) => {
      const query = search.toLowerCase();

      const matchesSearch =
        customer.name.toLowerCase().includes(query) ||
        customer.email.toLowerCase().includes(query) ||
        customer.company.toLowerCase().includes(query) ||
        customer.phone.includes(search);

      const matchesFilter =
        filter === 'All' || customer.status === filter;

      return matchesSearch && matchesFilter;
    });
  }, [customers, search, filter]);

  const activeCount = customers.filter(
    (customer) => customer.status === 'Active',
  ).length;

  const leadCount = customers.filter(
    (customer) => customer.status === 'Lead',
  ).length;

  function openAddModal() {
    setFormError('');
    setEditingId(null);
    setForm(emptyForm);
    setShowModal(true);
  }

  function openEditModal(customer: Customer) {
    setFormError('');
    setEditingId(customer.id);
    setForm({
      name: customer.name,
      email: customer.email,
      phone: customer.phone,
      company: customer.company,
      status: customer.status,
      notes: customer.notes,
    });
    setShowModal(true);
  }

  async function saveCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;

    const existing = customers.find((customer) => customer.id === editingId);
    const payload = {
      name: form.name,
      email: form.email.trim() || null,
      phone: form.phone.trim() || null,
      organization: form.company.trim() || null,
      notes: form.notes.trim() || null,
      ...(existing?.status === form.status ? {} : { stage: statusStages[form.status] }),
    };

    setSaving(true);
    setFormError('');
    try {
      const response = await apiRequest<ApiEnvelope<ApiCustomer>>(
        editingId ? `/customers/${editingId}` : '/customers',
        { method: editingId ? 'PATCH' : 'POST', body: JSON.stringify(payload) },
      );
      const saved = displayCustomer(response.data);
      setCustomers((previous) =>
        editingId
          ? previous.map((customer) => customer.id === saved.id ? saved : customer)
          : [saved, ...previous],
      );
      setShowModal(false);
      setEditingId(null);
      setForm(emptyForm);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : 'Could not save the customer.');
    } finally {
      setSaving(false);
    }
  }

  async function deleteCustomer(id: string) {
    if (saving || !window.confirm('Are you sure you want to delete this customer?')) return;

    setSaving(true);
    setLoadError('');
    try {
      await apiRequest<ApiEnvelope<null>>(`/customers/${id}`, { method: 'DELETE' });
      setCustomers((previous) => previous.filter((customer) => customer.id !== id));
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Could not delete the customer.');
    } finally {
      setSaving(false);
    }
  }

  const inputStyle = {
    width: '100%',
    padding: '11px 12px',
    border: '1px solid #dce2ea',
    borderRadius: '8px',
    fontSize: '14px',
    outline: 'none',
    background: '#fff',
    color: '#172033',
    boxSizing: 'border-box' as const,
  };

  const buttonStyle = {
    border: 'none',
    borderRadius: '8px',
    padding: '10px 16px',
    cursor: 'pointer',
    fontWeight: 600,
    fontSize: '13px',
  };

  return (
    <main style={{
      padding: '28px',
      minHeight: '100vh',
      background: '#f7f8fc',
      color: '#172033',
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: '16px',
        marginBottom: '26px',
      }}>
        <div>
          <Link href="/dashboard" className="text-link">← Back to workspace</Link>
          <h1 style={{ fontSize: '27px', margin: '8px 0 0', fontWeight: 750 }}>
            CRM & Customers
          </h1>
          <p style={{ color: '#718096', marginTop: '8px' }}>
            Manage your customers and business relationships.
          </p>
        </div>

        <button
          onClick={openAddModal}
          disabled={!ready || saving}
          style={{
            ...buttonStyle,
            background: '#635bff',
            color: '#fff',
            padding: '12px 18px',
          }}
        >
          + Add Customer
        </button>
      </div>

      {loadError && <p role="alert" style={{ color: '#a12828' }}>{loadError}</p>}

      {/* Statistics */}
      <section style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
        gap: '16px',
        marginBottom: '24px',
      }}>
        {[
          { label: 'Total Customers', value: customers.length, icon: '👥' },
          { label: 'Active Customers', value: activeCount, icon: '✓' },
          { label: 'Potential Leads', value: leadCount, icon: '✦' },
        ].map((item) => (
          <div key={item.label} style={{
            background: '#fff',
            border: '1px solid #e8ebf1',
            borderRadius: '12px',
            padding: '20px',
          }}>
            <div style={{ color: '#718096', fontSize: '13px' }}>
              {item.label}
            </div>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginTop: '12px',
            }}>
              <strong style={{ fontSize: '28px' }}>{item.value}</strong>
              <span style={{ fontSize: '23px' }}>{item.icon}</span>
            </div>
          </div>
        ))}
      </section>

      {/* Customer table */}
      <section style={{
        background: '#fff',
        border: '1px solid #e8ebf1',
        borderRadius: '12px',
        overflow: 'hidden',
      }}>
        <div style={{
          padding: '20px',
          display: 'flex',
          flexWrap: 'wrap',
          gap: '12px',
          justifyContent: 'space-between',
          borderBottom: '1px solid #edf0f4',
        }}>
          <div>
            <h2 style={{ fontSize: '17px', margin: 0 }}>All Customers</h2>
            <p style={{ color: '#8490a3', fontSize: '12px', margin: '5px 0 0' }}>
              {filteredCustomers.length} customer(s) found
            </p>
          </div>

          <div style={{
            display: 'flex',
            gap: '10px',
            flexWrap: 'wrap',
          }}>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search customers..."
              aria-label="Search customers"
              style={{ ...inputStyle, width: '220px' }}
            />

            <select
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              aria-label="Filter customers by status"
              style={{ ...inputStyle, width: '140px' }}
            >
              <option value="All">All Status</option>
              <option value="Active">Active</option>
              <option value="Inactive">Inactive</option>
              <option value="Lead">Lead</option>
            </select>
          </div>
        </div>

        {!ready ? (
          <p style={{ padding: '30px', color: '#718096' }}>
            Loading customers...
          </p>
        ) : filteredCustomers.length === 0 ? (
          <div style={{
            padding: '55px 20px',
            textAlign: 'center',
            color: '#718096',
          }}>
            <div style={{ fontSize: '35px' }}>👥</div>
            <h3 style={{ color: '#273449' }}>No customers found</h3>
            <p>Add a customer or change your search filters.</p>
            <button
              onClick={openAddModal}
              style={{
                ...buttonStyle,
                background: '#635bff',
                color: '#fff',
              }}
            >
              + Add your first customer
            </button>
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{
              width: '100%',
              borderCollapse: 'collapse',
              minWidth: '750px',
              textAlign: 'left',
            }}>
              <thead>
                <tr style={{ background: '#f9fafc', color: '#718096' }}>
                  {['Customer', 'Company', 'Phone', 'Status', 'Actions'].map(
                    (heading) => (
                      <th key={heading} style={{
                        padding: '14px 18px',
                        fontSize: '12px',
                        fontWeight: 600,
                      }}>
                        {heading}
                      </th>
                    ),
                  )}
                </tr>
              </thead>

              <tbody>
                {filteredCustomers.map((customer) => (
                  <tr key={customer.id} style={{
                    borderTop: '1px solid #edf0f4',
                  }}>
                    <td style={{ padding: '15px 18px' }}>
                      <strong style={{ fontSize: '14px' }}>
                        {customer.name}
                      </strong>
                      <div style={{
                        color: '#8490a3',
                        fontSize: '12px',
                        marginTop: '4px',
                      }}>
                        {customer.email}
                      </div>
                    </td>

                    <td style={{ padding: '15px 18px', fontSize: '13px' }}>
                      {customer.company || '—'}
                    </td>

                    <td style={{ padding: '15px 18px', fontSize: '13px' }}>
                      {customer.phone || '—'}
                    </td>

                    <td style={{ padding: '15px 18px' }}>
                      <span style={{
                        padding: '5px 10px',
                        borderRadius: '20px',
                        fontSize: '11px',
                        fontWeight: 600,
                        background:
                          customer.status === 'Active' ? '#e6f8ee' :
                          customer.status === 'Lead' ? '#fff4dc' : '#edf0f4',
                        color:
                          customer.status === 'Active' ? '#16834a' :
                          customer.status === 'Lead' ? '#a56b08' : '#64748b',
                      }}>
                        {customer.status}
                      </span>
                    </td>

                    <td style={{ padding: '15px 18px' }}>
                      <div style={{ display: 'flex', gap: '8px' }}>
                        <button
                          onClick={() => openEditModal(customer)}
                          style={{
                            ...buttonStyle,
                            background: '#eef0ff',
                            color: '#5148d8',
                            padding: '7px 11px',
                          }}
                        >
                          Edit
                        </button>

                        <button
                          onClick={() => deleteCustomer(customer.id)}
                          disabled={saving}
                          style={{
                            ...buttonStyle,
                            background: '#fff0f0',
                            color: '#d04444',
                            padding: '7px 11px',
                          }}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Add/Edit modal */}
      {showModal && (
        <div
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setShowModal(false);
            }
          }}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.55)',
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            padding: '16px',
            zIndex: 1000,
          }}
        >
          <form
            onSubmit={saveCustomer}
            style={{
              background: '#fff',
              borderRadius: '14px',
              padding: '25px',
              width: '100%',
              maxWidth: '520px',
              maxHeight: '90vh',
              overflowY: 'auto',
              boxShadow: '0 20px 60px rgba(0,0,0,0.2)',
            }}
          >
            {formError && <p role="alert" style={{ color: '#a12828' }}>{formError}</p>}
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '22px',
            }}>
              <h2 style={{ margin: 0, fontSize: '20px' }}>
                {editingId ? 'Edit Customer' : 'Add New Customer'}
              </h2>

              <button
                type="button"
                onClick={() => setShowModal(false)}
                disabled={saving}
                aria-label="Close dialog"
                style={{
                  border: 'none',
                  background: 'transparent',
                  cursor: 'pointer',
                  fontSize: '23px',
                }}
              >
                ×
              </button>
            </div>

            <div style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: '15px',
            }}>
              <label style={{ fontSize: '13px', fontWeight: 600 }}>
                Full Name *
                <input
                  required
                  value={form.name}
                  onChange={(event) =>
                    setForm({ ...form, name: event.target.value })
                  }
                  placeholder="Customer name"
                  style={{ ...inputStyle, marginTop: '7px' }}
                />
              </label>

              <label style={{ fontSize: '13px', fontWeight: 600 }}>
                Email
                <input
                  type="email"
                  value={form.email}
                  onChange={(event) =>
                    setForm({ ...form, email: event.target.value })
                  }
                  placeholder="email@example.com"
                  style={{ ...inputStyle, marginTop: '7px' }}
                />
              </label>

              <label style={{ fontSize: '13px', fontWeight: 600 }}>
                Phone
                <input
                  value={form.phone}
                  onChange={(event) =>
                    setForm({ ...form, phone: event.target.value })
                  }
                  placeholder="Phone number"
                  style={{ ...inputStyle, marginTop: '7px' }}
                />
              </label>

              <label style={{ fontSize: '13px', fontWeight: 600 }}>
                Company
                <input
                  value={form.company}
                  onChange={(event) =>
                    setForm({ ...form, company: event.target.value })
                  }
                  placeholder="Company name"
                  style={{ ...inputStyle, marginTop: '7px' }}
                />
              </label>

              <label style={{
                fontSize: '13px',
                fontWeight: 600,
                gridColumn: '1 / -1',
              }}>
                Status
                <select
                  value={form.status}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      status: event.target.value as CustomerStatus,
                    })
                  }
                  style={{ ...inputStyle, marginTop: '7px' }}
                >
                  <option value="Active">Active</option>
                  <option value="Inactive">Inactive</option>
                  <option value="Lead">Lead</option>
                </select>
              </label>

              <label style={{
                fontSize: '13px',
                fontWeight: 600,
                gridColumn: '1 / -1',
              }}>
                Notes
                <textarea
                  rows={3}
                  value={form.notes}
                  onChange={(event) =>
                    setForm({ ...form, notes: event.target.value })
                  }
                  placeholder="Additional customer information..."
                  style={{
                    ...inputStyle,
                    marginTop: '7px',
                    resize: 'vertical',
                  }}
                />
              </label>
            </div>

            <div style={{
              display: 'flex',
              justifyContent: 'flex-end',
              gap: '10px',
              marginTop: '24px',
            }}>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                disabled={saving}
                style={{
                  ...buttonStyle,
                  background: '#edf0f4',
                  color: '#475569',
                }}
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={saving}
                style={{
                  ...buttonStyle,
                  background: '#635bff',
                  color: '#fff',
                }}
              >
                {editingId ? 'Save Changes' : 'Add Customer'}
              </button>
            </div>
          </form>
        </div>
      )}
    </main>
  );
}

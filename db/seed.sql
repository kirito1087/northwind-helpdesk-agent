-- Demo data. Fictional company, fictional people.
INSERT INTO employees (email, full_name, department, title, manager_email, location, start_date, employment_type) VALUES
  ('arjun.mehta@northwind.example',  'Arjun Mehta',    'Platform Engineering', 'Software Engineer II',      'priya.raghavan@northwind.example', 'Pune, IN',        DATE '2024-07-15', 'full-time'),
  ('priya.raghavan@northwind.example','Priya Raghavan', 'Platform Engineering', 'Engineering Manager',       'vikram.rao@northwind.example',     'Pune, IN',        DATE '2021-02-01', 'full-time'),
  ('vikram.rao@northwind.example',   'Vikram Rao',      'Platform Engineering', 'Director of Engineering',   NULL,                               'Bengaluru, IN',   DATE '2019-05-20', 'full-time'),
  ('sara.iyer@northwind.example',    'Sara Iyer',       'People Operations',    'HR Business Partner',       'vikram.rao@northwind.example',     'Pune, IN',        DATE '2022-11-07', 'full-time'),
  ('daniel.osei@northwind.example',  'Daniel Osei',     'IT Service Desk',      'IT Support Specialist',     'priya.raghavan@northwind.example', 'Pune, IN',        DATE '2023-03-13', 'full-time'),
  ('mei.lin@northwind.example',      'Mei Lin',         'Data Platform',        'Data Engineer',             'priya.raghavan@northwind.example', 'Remote, SG',      DATE '2025-01-06', 'full-time')
ON CONFLICT (email) DO NOTHING;

INSERT INTO assets (asset_tag, kind, model, assigned_email, issued_on) VALUES
  ('NW-LT-1042', 'laptop',  'ThinkPad T14 Gen 5', 'arjun.mehta@northwind.example', DATE '2024-07-15'),
  ('NW-LT-1043', 'laptop',  'MacBook Pro 14 M3',  'priya.raghavan@northwind.example', DATE '2023-09-01'),
  ('NW-MN-2210', 'monitor', 'Dell U2723QE',       'arjun.mehta@northwind.example', DATE '2024-07-20'),
  ('NW-LT-1051', 'laptop',  'ThinkPad T14 Gen 5', 'daniel.osei@northwind.example', DATE '2023-03-13')
ON CONFLICT (asset_tag) DO NOTHING;

INSERT INTO tickets (employee_email, title, category, priority, description, status) VALUES
  ('arjun.mehta@northwind.example', 'Monitor flickers on wake', 'hardware', 'low',    'External monitor drops signal for ~2s after sleep.', 'resolved'),
  ('mei.lin@northwind.example',     'VPN drops every 10 minutes', 'network', 'normal', 'Client reconnects automatically but drops mid-call.', 'open');

INSERT INTO policy_acknowledgements (employee_email, policy_slug, acknowledged_on) VALUES
  ('arjun.mehta@northwind.example', 'security-and-acceptable-use', DATE '2026-01-08'),
  ('arjun.mehta@northwind.example', 'leave-and-time-off',         DATE '2026-01-08'),
  ('mei.lin@northwind.example',     'security-and-acceptable-use', DATE '2026-01-09');

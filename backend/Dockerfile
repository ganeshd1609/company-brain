FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.* ./
COPY frontend/public public
COPY frontend/src src
ENV VITE_API_BASE_URL=""
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m brain
COPY backend/app app
COPY backend/alembic alembic
COPY backend/alembic.ini .
COPY skills/*.yaml /srv/skills/
COPY data/documents/complaint_escalation_policy.md data/documents/discount_approval_policy.md data/documents/refund_policy_v2.1.md data/documents/refund_processing_sop_v1.4.md /srv/data/documents/
COPY data/company/customers.json data/company/employees.json data/company/orders.json data/company/hr_demo_policy.json data/company/employee_onboarding_policy_v1.0.md /srv/data/company/
COPY data/events/support_process_events.csv /srv/data/events/
COPY data/tickets/support_tickets.json /srv/data/tickets/
COPY --from=ui /ui/dist /srv/site
RUN mkdir -p /srv/skills/generated /srv/state && chown brain /srv/skills/generated /srv/state
USER brain
EXPOSE 8000
CMD ["python", "-m", "app.bootstrap"]

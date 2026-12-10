import { redirect } from "next/navigation";

export default function AdminPage() {
  const djangoAdminUrl = (
    process.env.DJANGO_ADMIN_URL ??
    process.env.DJANGO_API_URL ??
    "http://127.0.0.1:8000"
  ).replace(/\/+$/, "");

  redirect(`${djangoAdminUrl}/admin/`);
}

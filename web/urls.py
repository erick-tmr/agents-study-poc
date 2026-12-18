from django.urls import path

from web import views

app_name = "web"

urlpatterns = [
    path("", views.home, name="home"),
    path("benchmarks/", views.benchmark_runs, name="benchmark_runs"),
    path("benchmarks/<int:run_id>/", views.benchmark_run, name="benchmark_run"),
    path("llm-calls/", views.llm_calls, name="llm_calls"),
]

from django.contrib import admin
from django.urls import path
from fieldroom import site

urlpatterns = [path("admin/", admin.site.urls), path("fieldroom/", site.urls)]

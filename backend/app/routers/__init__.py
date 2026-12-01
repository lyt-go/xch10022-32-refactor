"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import evidence, resource

# 证据路由含 /api/evidence 固定前缀，必须先于通用 {module}/{entry_id} 注册，
# 否则 figures、features 等路径会被通用资源路由当作 entry_id 拦截。
ROUTERS = [evidence, resource]

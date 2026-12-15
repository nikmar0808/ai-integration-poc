"""The mock work-order REST API (FastAPI), standing in for Maximo's REST interface.

It trusts nobody: every request needs a token issued for audience workorder-api, and each operation
needs a scope. Approving is a separate scope (workorders.approve) that only the supervisor's console has,
so no AI-facing client can approve anything, whatever it is told to do.
Run: python -m poc.workorders   (http://127.0.0.1:8200, docs at /docs)
"""
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..auth import Caller, JwtVerifier, TokenRejected
from ..schema import FailureCode
from .store import ASSETS, Store

Status = Literal["WAPPR", "APPR", "INPRG", "COMP"]


class NewWorkOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str = Field(pattern=r"^[A-Z]{1,3}-\d{2,5}$")
    failure_code: FailureCode
    priority: int = Field(ge=1, le=4)
    summary: str = Field(min_length=10, max_length=160)


def create_app(verifier: JwtVerifier | None = None, store: Store | None = None) -> FastAPI:
    app = FastAPI(title="Northvale work orders (mock)", version="1.0")
    app.state.store = store or Store()
    app.state.verifier = verifier or JwtVerifier(audience="workorder-api")

    def caller(authorization: str = Header(default="")) -> Caller:
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": "Bearer"})
        try:
            return app.state.verifier.verify(authorization[7:])
        except TokenRejected as err:
            raise HTTPException(401, str(err), headers={"WWW-Authenticate": "Bearer"}) from err

    def need(scope: str):
        def check(c: Caller = Depends(caller)) -> Caller:
            if scope not in c.scopes:
                raise HTTPException(403, f"scope {scope} required")
            return c
        return check

    @app.get("/assets/{asset_id}")
    def get_asset(asset_id: str, c: Caller = Depends(need("workorders.read"))):
        if asset_id not in ASSETS:
            raise HTTPException(404, f"asset {asset_id} not found")
        return ASSETS[asset_id]

    @app.get("/workorders")
    def list_work_orders(asset_id: str, status: Status | None = None, c: Caller = Depends(need("workorders.read"))):
        return [w for w in app.state.store.work_orders.values()
                if w["asset_id"] == asset_id and (status is None or w["status"] == status)]

    @app.post("/workorders", status_code=201)
    def create_work_order(body: NewWorkOrder, c: Caller = Depends(need("workorders.write")),
                          x_on_behalf_of: str = Header(default="")):
        if body.asset_id not in ASSETS:
            raise HTTPException(404, f"asset {body.asset_id} not found")
        wo = {"wonum": app.state.store.next_wonum(), **body.model_dump(), "status": "WAPPR",
              "created_by": c.client_id, "on_behalf_of": x_on_behalf_of or None}
        app.state.store.work_orders[wo["wonum"]] = wo
        return wo

    @app.post("/workorders/{wonum}/approve")
    def approve(wonum: str, c: Caller = Depends(need("workorders.approve"))):
        wo = app.state.store.work_orders.get(wonum)
        if wo is None:
            raise HTTPException(404, f"{wonum} not found")
        if wo["status"] != "WAPPR":
            raise HTTPException(409, f"{wonum} is {wo['status']}, not WAPPR")
        wo.update(status="APPR", approved_by=c.client_id)
        return wo

    return app

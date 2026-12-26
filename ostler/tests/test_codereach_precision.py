from __future__ import annotations

from ostler.book.codereach import CodeReach
from ostler.book.codeunits import read_unit

from book_fakes import code_repo, commit_files


def _reach(repo, ref: str = "HEAD") -> CodeReach:
    reach = CodeReach(str(repo), ref)
    return reach


def test_go_interface_matching_checks_signature_arity(tmp_path):
    files = {
        "api/go.mod": "module example.com/api\n\ngo 1.22\n",
        "api/svc/signup.go": (
            "package svc\n\n"
            "type SignupService interface {\n"
            "\tSignup(ctx string, req string) (string, error)\n"
            "}\n\n"
            "type RealSignup struct{}\n\n"
            "func (s *RealSignup) Signup(ctx string, req string) (string, error) {\n"
            "\treturn req, nil\n"
            "}\n"
        ),
        "api/ctrl/signup.go": (
            "package ctrl\n\n"
            "import \"example.com/api/svc\"\n\n"
            "type SignupController struct {\n"
            "\tservice svc.SignupService\n"
            "}\n\n"
            "func (c *SignupController) Handle(ctx string, req string) (string, error) {\n"
            "\treturn c.service.Signup(ctx, req)\n"
            "}\n"
        ),
        "api/ctrl/orders.go": (
            "package ctrl\n\n"
            "type OrdersController struct{}\n\n"
            "func (c *OrdersController) DeleteOrder(id string) string {\n"
            "\treturn id\n"
            "}\n"
        ),
        "api/server/server.go": (
            "package server\n\n"
            "import \"example.com/api/ctrl\"\n\n"
            "type Server struct {\n"
            "\tsignup *ctrl.SignupController\n"
            "\torders *ctrl.OrdersController\n"
            "}\n\n"
            "func (s *Server) Signup(w string, r string) {\n"
            "\t_, _ = s.signup.Handle(w, r)\n"
            "}\n\n"
            "func (s *Server) DeleteOrder(w string, r string) {\n"
            "\t_ = s.orders.DeleteOrder(r)\n"
            "}\n"
        ),
    }
    repo = tmp_path / "app"
    code_repo(repo, files)
    reach = _reach(repo)
    reached = reach.reach("api/ctrl/signup.go", "SignupController.Handle")
    assert "api/svc/signup.go" in reached.files
    assert "api/server/server.go" not in reached.files
    assert "api/ctrl/orders.go" not in reached.files


def test_codereach_ignores_mock_directories(tmp_path):
    files = {
        "api/go.mod": "module example.com/api\n\ngo 1.22\n",
        "api/svc/signup.go": (
            "package svc\n\n"
            "type SignupService interface {\n"
            "\tSignup(ctx string, req string) (string, error)\n"
            "}\n"
        ),
        "api/svc/mocks/signup_service.go": (
            "package mocks\n\n"
            "type MockSignupService struct{}\n\n"
            "func (m *MockSignupService) Signup(ctx string, req string) (string, error) {\n"
            "\treturn \"mock\", nil\n"
            "}\n"
        ),
        "api/ctrl/signup.go": (
            "package ctrl\n\n"
            "import \"example.com/api/svc\"\n\n"
            "type SignupController struct {\n"
            "\tservice svc.SignupService\n"
            "}\n\n"
            "func (c *SignupController) Handle(ctx string, req string) (string, error) {\n"
            "\treturn c.service.Signup(ctx, req)\n"
            "}\n"
        ),
    }
    repo = tmp_path / "app"
    code_repo(repo, files)
    reach = _reach(repo)
    reached = reach.reach("api/ctrl/signup.go", "SignupController.Handle")
    assert "api/svc/mocks/signup_service.go" not in reached.files


def test_typescript_class_methods_with_return_types_split_out_of_class_body(tmp_path):
    api_v1 = (
        "export class ApiClient {\n"
        "  private baseUrl: string;\n\n"
        "  constructor(baseUrl: string) {\n"
        "    this.baseUrl = baseUrl;\n"
        "  }\n\n"
        "  async getProfile(): Promise<string> {\n"
        "    return this.baseUrl + '/profile';\n"
        "  }\n\n"
        "  async request<T>(url: string): Promise<T> {\n"
        "    return url as unknown as T;\n"
        "  }\n\n"
        "  async moveElement(\n"
        "    groupId: string,\n"
        "    itemId: string,\n"
        "  ): Promise<string> {\n"
        "    return groupId + itemId;\n"
        "  }\n"
        "}\n\n"
        "export const api = new ApiClient('');\n"
    )
    unit = read_unit("web/api.ts", api_v1)
    names = {s.name for s in unit.symbols}
    assert "ApiClient.getProfile" in names
    assert "ApiClient.request" in names
    assert "ApiClient.moveElement" in names

    profile_page = (
        "import { api } from './api';\n\n"
        "export async function loadProfile(): Promise<string> {\n"
        "  return api.getProfile();\n"
        "}\n"
    )
    repo = tmp_path / "app"
    base = code_repo(repo, {"web/api.ts": api_v1, "web/profile.ts": profile_page})
    api_v2 = api_v1.replace(
        "    return groupId + itemId;\n  }\n}",
        "    return groupId + ':' + itemId;\n  }\n\n  async deleteElement(id: string): Promise<void> {\n    return;\n  }\n}",
    )
    commit_files(repo, {"web/api.ts": api_v2})
    before = _reach(repo, base).reach("web/profile.ts", "loadProfile").digest
    after = _reach(repo, "HEAD").reach("web/profile.ts", "loadProfile").digest
    assert before == after

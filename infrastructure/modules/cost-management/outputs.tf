output "budget_name" { value = aws_budgets_budget.monthly.name }
output "monthly_budget_amount" { value = aws_budgets_budget.monthly.limit_amount }

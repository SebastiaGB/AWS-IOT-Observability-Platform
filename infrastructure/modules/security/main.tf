data "aws_ec2_managed_prefix_list" "cloudfront_origin" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

resource "aws_security_group" "alb" {
  name        = "${var.name}-alb-sg"
  description = "Internal ALB accepts HTTP only from CloudFront origin-facing networks."
  vpc_id      = var.vpc_id
  ingress {
    description     = "CloudFront VPC Origin"
    protocol        = "tcp"
    from_port       = 80
    to_port         = 80
    prefix_list_ids = [data.aws_ec2_managed_prefix_list.cloudfront_origin.id]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-alb-sg" })
}

resource "aws_security_group" "backend" {
  name        = "${var.name}-backend-sg"
  description = "Elastic Beanstalk instances accept traffic only from the internal ALB."
  vpc_id      = var.vpc_id
  ingress {
    description     = "Backend HTTP from ALB"
    protocol        = "tcp"
    from_port       = 80
    to_port         = 80
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-backend-sg" })
}

resource "aws_security_group" "simulator" {
  name        = "${var.name}-simulator-sg"
  description = "Simulator has no inbound traffic."
  vpc_id      = var.vpc_id
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-simulator-sg" })
}

resource "aws_security_group" "grafana" {
  name        = "${var.name}-grafana-sg"
  description = "Grafana accepts HTTP only from the internal ALB."
  vpc_id      = var.vpc_id
  ingress {
    description     = "Grafana HTTP from ALB"
    protocol        = "tcp"
    from_port       = 3000
    to_port         = 3000
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-grafana-sg" })
}

resource "aws_security_group" "rds" {
  name        = "${var.name}-rds-sg"
  description = "PostgreSQL accepts connections from backend, simulator, and Grafana."
  vpc_id      = var.vpc_id
  ingress {
    description     = "PostgreSQL from backend"
    protocol        = "tcp"
    from_port       = 5432
    to_port         = 5432
    security_groups = [aws_security_group.backend.id]
  }
  ingress {
    description     = "PostgreSQL from simulator"
    protocol        = "tcp"
    from_port       = 5432
    to_port         = 5432
    security_groups = [aws_security_group.simulator.id]
  }
  ingress {
    description     = "PostgreSQL from Grafana"
    protocol        = "tcp"
    from_port       = 5432
    to_port         = 5432
    security_groups = [aws_security_group.grafana.id]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-rds-sg" })
}

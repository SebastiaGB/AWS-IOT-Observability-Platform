resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = merge(var.tags, { Name = "${var.name}-vpc" })
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = merge(var.tags, { Name = "${var.name}-igw" })
}

locals {
  subnets = {
    public_a = { cidr = "10.0.1.0/24", az = var.availability_zones[0], tier = "public" }
    public_b = { cidr = "10.0.2.0/24", az = var.availability_zones[1], tier = "public" }
    app_a    = { cidr = "10.0.11.0/24", az = var.availability_zones[0], tier = "application" }
    app_b    = { cidr = "10.0.12.0/24", az = var.availability_zones[1], tier = "application" }
    data_a   = { cidr = "10.0.21.0/24", az = var.availability_zones[0], tier = "data" }
    data_b   = { cidr = "10.0.22.0/24", az = var.availability_zones[1], tier = "data" }
  }
}

resource "aws_subnet" "this" {
  for_each = local.subnets

  vpc_id                  = aws_vpc.this.id
  cidr_block              = each.value.cidr
  availability_zone       = each.value.az
  map_public_ip_on_launch = each.value.tier == "public"
  tags = merge(var.tags, {
    Name = "${var.name}-${replace(each.key, "_", "-")}-subnet"
    Tier = each.value.tier
  })
}

resource "aws_eip" "nat" {
  domain = "vpc"
  tags   = merge(var.tags, { Name = "${var.name}-nat-eip" })
}

resource "aws_nat_gateway" "this" {
  allocation_id = aws_eip.nat.id
  subnet_id     = aws_subnet.this["public_a"].id
  depends_on    = [aws_internet_gateway.this]
  tags          = merge(var.tags, { Name = "${var.name}-nat" })
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = merge(var.tags, { Name = "${var.name}-public-rt" })
}

resource "aws_route_table" "application" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.this.id
  }
  tags = merge(var.tags, { Name = "${var.name}-application-rt" })
}

resource "aws_route_table" "data" {
  vpc_id = aws_vpc.this.id
  tags   = merge(var.tags, { Name = "${var.name}-data-rt" })
}

resource "aws_route_table_association" "public" {
  for_each       = toset(["public_a", "public_b"])
  subnet_id      = aws_subnet.this[each.key].id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table_association" "application" {
  for_each       = toset(["app_a", "app_b"])
  subnet_id      = aws_subnet.this[each.key].id
  route_table_id = aws_route_table.application.id
}

resource "aws_route_table_association" "data" {
  for_each       = toset(["data_a", "data_b"])
  subnet_id      = aws_subnet.this[each.key].id
  route_table_id = aws_route_table.data.id
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.application.id, aws_route_table.data.id]
  tags              = merge(var.tags, { Name = "${var.name}-s3-endpoint" })
}

resource "aws_security_group" "endpoints" {
  name        = "${var.name}-endpoints-sg"
  description = "HTTPS to interface endpoints from application subnets."
  vpc_id      = aws_vpc.this.id
  ingress {
    description = "HTTPS from application subnets"
    protocol    = "tcp"
    from_port   = 443
    to_port     = 443
    cidr_blocks = [local.subnets.app_a.cidr, local.subnets.app_b.cidr]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = merge(var.tags, { Name = "${var.name}-endpoints-sg" })
}

resource "aws_vpc_endpoint" "interface" {
  for_each = toset(["ecr.api", "ecr.dkr", "logs", "secretsmanager"])

  vpc_id              = aws_vpc.this.id
  service_name        = "com.amazonaws.${var.region}.${each.key}"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.this["app_a"].id, aws_subnet.this["app_b"].id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags = merge(var.tags, {
    Name = "${var.name}-${replace(each.key, ".", "-")}-endpoint"
  })
}

"""
CareerAgent API — Services Layer

Business logic services:
- ProfileService: Profile CRUD + S3 canonical export
- BedrockClient: Async AWS Bedrock Runtime wrapper
- ProfileParserService: Raw resume text → structured UserProfileDocument via Claude Haiku
- JobNormalizer: Platform-specific job normalization + SHA-256 deduplication (Phase 3)
- JobDiscoveryService: Greenhouse / Lever / Ashby async connectors + MongoDB store (Phase 3)
- SQSService: Async SQS message producer/consumer for all CareerAgent queues (Phase 3)
"""

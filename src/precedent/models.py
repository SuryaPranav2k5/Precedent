from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SourceType(str, Enum):
    INCIDENT = "incident"
    ADR = "adr"
    COMMIT = "commit"


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Decision(str, Enum):
    ALLOW = "ALLOW"
    REQUIRE_CONFIRM = "REQUIRE_CONFIRM"
    BLOCK = "BLOCK"


class Incident(BaseModel):
    id: str
    title: str
    date: Optional[str] = None
    root_cause: str
    affected_files: List[str] = Field(default_factory=list)
    severity: Severity = Severity.MEDIUM
    summary: str
    content: str


class ADR(BaseModel):
    id: str
    title: str
    status: Optional[str] = "Accepted"
    date: Optional[str] = None
    decision: str
    consequences: Optional[str] = None
    affected_files: List[str] = Field(default_factory=list)
    content: str


class PrecedentRecord(BaseModel):
    id: str
    entity_path: str  # File path or symbol name related to this item
    source_type: SourceType
    source_id: str
    title: str
    summary: str
    root_cause: Optional[str] = None
    severity: Optional[Severity] = None
    affected_files: List[str] = Field(default_factory=list)
    last_verified_at: Optional[str] = None
    content: str

    def to_metadata(self) -> Dict[str, Any]:
        """Convert record metadata for ChromaDB filtering & retrieval."""
        return {
            "entity_path": self.entity_path,
            "source_type": self.source_type.value,
            "source_id": self.source_id,
            "title": self.title,
            "summary": self.summary,
            "severity": self.severity.value if self.severity else "",
            "affected_files": ",".join(self.affected_files),
        }


class MatchResult(BaseModel):
    record: PrecedentRecord
    score: float  # Vector similarity distance or relevance score
    is_exact_path_match: bool = False


class CheckResult(BaseModel):
    decision: Decision
    exact_match: bool
    top_score: float
    matches: List[MatchResult] = Field(default_factory=list)
    explanation: Optional[str] = None
    citations: List[str] = Field(default_factory=list)

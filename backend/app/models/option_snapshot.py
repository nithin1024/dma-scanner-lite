from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Index
from app.database.session import Base


class OptionChainSnapshotModel(Base):
    """Lightweight periodic option-chain snapshot for Past Snapshots mode."""
    __tablename__ = "option_chain_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    captured_at = Column(DateTime(timezone=True), nullable=False, index=True)
    underlying = Column(String(20), nullable=False, index=True)
    expiry = Column(String(20), nullable=False, index=True)
    spot_price = Column(Float, nullable=False)
    atm_strike = Column(Float, nullable=False)
    oi_pcr = Column(Float, nullable=True)
    vol_pcr = Column(Float, nullable=True)
    max_pain = Column(Float, nullable=True)
    s1_strike = Column(Float, nullable=True)
    s2_strike = Column(Float, nullable=True)
    r1_strike = Column(Float, nullable=True)
    r2_strike = Column(Float, nullable=True)
    payload_json = Column(Text, nullable=False)

    __table_args__ = (
        Index("ix_snap_underlying_expiry_time", "underlying", "expiry", "captured_at"),
    )

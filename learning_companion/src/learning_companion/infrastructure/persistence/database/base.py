from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import MetaData

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    """
    SQLAlchemy ORM声明式基类
    - 统一 ORM 模型的声明方式。
    - 收集模型的表结构元数据。
    - 为后续 Alembic 自动发现模型提供 Base.metadata。
    """
    # MetaData 是 SQLAlchemy 管理数据库表结构的元数据集合
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
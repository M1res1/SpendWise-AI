from sqlalchemy.orm import Session

from app.models import Prediction


class PredictionRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, prediction: Prediction) -> Prediction:
        self.db.add(prediction)
        self.db.commit()
        return prediction

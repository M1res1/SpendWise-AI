"""Classic baselines (scikit-learn, reused library):
  1. majority class   2. TF-IDF words + Logistic Regression   3. TF-IDF char n-grams + Logistic Regression
Run:  python baselines.py
"""
import os
import pickle
import time
from collections import Counter

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from common import RESULTS, file_mb, load, score

os.makedirs(RESULTS, exist_ok=True)
X, y = load("train")

# 1. majority class: always answers the most common training label
top = Counter(y).most_common(1)[0][0]
score(lambda texts: [top] * len(texts), "majority",
      dict(model="Majority class", family="baseline", built_by="team (trivial)",
           params=0, size_mb=0, train_sec=0, device="cpu"))

# 2 + 3. TF-IDF + Logistic Regression
configs = {
    "tfidf_word": ("TF-IDF words + LogReg", dict(analyzer="word", ngram_range=(1, 2), min_df=1)),
    "tfidf_char": ("TF-IDF char 2-5 + LogReg", dict(analyzer="char_wb", ngram_range=(2, 5), min_df=1)),
}
for key, (label, vec_args) in configs.items():
    pipe = make_pipeline(TfidfVectorizer(lowercase=True, sublinear_tf=True, **vec_args),
                         LogisticRegression(C=10, max_iter=2000))
    t0 = time.time()
    pipe.fit(X, y)
    train_sec = time.time() - t0
    path = os.path.join(RESULTS, f"{key}.pkl")
    pickle.dump(pipe, open(path, "wb"))
    vec, clf = pipe.steps[0][1], pipe.steps[1][1]
    score(pipe.predict, key,
          dict(model=label, family="classic ML", built_by="team, sklearn library",
               params=clf.coef_.size + clf.intercept_.size, size_mb=round(file_mb(path), 2),
               train_sec=round(train_sec, 1), device="cpu"))

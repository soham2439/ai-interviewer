"""Interview prompts and assessment criteria from the original desktop app."""

QUESTION_BANK = {
    "Technical": {
        "Easy": [
            "What is overfitting in machine learning?",
            "What is the difference between precision and recall?",
            "What is a neural network?",
            "What is the difference between supervised and unsupervised learning?",
            "What is a confusion matrix?",
        ],
        "Medium": [
            "Explain bias-variance tradeoff.",
            "What is gradient descent and how does it work?",
            "Explain the difference between L1 and L2 regularization.",
            "What are the advantages and disadvantages of decision trees?",
            "How does a convolutional neural network process an image?",
        ],
        "Hard": [
            "Explain the mathematics behind backpropagation.",
            "How would you design a recommendation system for a streaming platform?",
            "Compare and contrast transformer architecture with RNNs for sequence tasks.",
            "Explain how dropout works as a regularization technique and why it is effective.",
            "How would you handle class imbalance in a dataset with 99% negative samples?",
        ],
    },
    "Behavioral": {
        "Easy": [
            "Tell me about yourself.",
            "Why should we hire you?",
            "What are your strengths and weaknesses?",
            "Why are you interested in this role?",
            "Where do you see yourself in five years?",
        ],
        "Medium": [
            "Describe a challenging project you worked on.",
            "Tell me about a time you had a disagreement with a teammate. How did you resolve it?",
            "How do you prioritize tasks when you have multiple deadlines?",
            "Describe a situation where you had to learn something new quickly.",
            "Tell me about a time you received critical feedback. How did you respond?",
        ],
        "Hard": [
            "Tell me about a time you failed at something significant. What did you learn?",
            "Describe a situation where you had to influence someone without direct authority.",
            "How do you handle a situation where you strongly disagree with your manager's decision?",
            "Tell me about a project that did not go as planned. How did you adapt?",
            "Describe the most complex problem you have solved and walk me through your process.",
        ],
    },
    "Situational": {
        "Easy": [
            "How do you handle pressure during deadlines?",
            "What would you do if you were assigned a task you had never done before?",
            "How would you handle working with a difficult coworker?",
        ],
        "Medium": [
            "If your project requirements changed halfway through, how would you adapt?",
            "What would you do if you discovered a critical bug right before a product launch?",
            "How would you explain a complex technical concept to a non-technical stakeholder?",
            "If you were given a project with unclear requirements, what steps would you take?",
        ],
        "Hard": [
            "You are leading a team and two members are in a conflict that is affecting productivity. How do you handle it?",
            "Your manager asks you to deliver a feature in half the time you estimated. What do you do?",
            "You realize a design decision you championed is causing performance issues in production. How do you handle it?",
        ],
    },
}

ANSWER_RUBRICS = {
    "tell me about yourself": [
        "professional background and experience",
        "relevant skills and expertise",
        "career goals and motivation",
        "education and qualifications",
    ],
    "overfitting": [
        "model performs well on training data but poorly on unseen data",
        "high variance and low bias",
        "regularization techniques to prevent overfitting",
        "cross-validation for detection",
    ],
    "bias-variance tradeoff": [
        "bias is error from wrong assumptions, variance is sensitivity to training data",
        "high bias leads to underfitting, high variance leads to overfitting",
        "tradeoff between model complexity and generalization",
        "optimal balance minimizes total error",
    ],
    "challenging project": [
        "specific project description and context",
        "technical challenges faced",
        "approach and solution implemented",
        "outcome and lessons learned",
    ],
    "pressure during deadlines": [
        "time management and prioritization",
        "breaking tasks into smaller pieces",
        "clear communication with team and stakeholders",
        "staying calm and focused under pressure",
    ],
    "precision and recall": [
        "precision is true positives divided by predicted positives",
        "recall is true positives divided by actual positives",
        "precision-recall tradeoff",
        "F1 score as harmonic mean of precision and recall",
    ],
    "why should we hire you": [
        "unique value proposition and relevant skills",
        "alignment with company goals and role requirements",
        "concrete examples of past achievements",
        "enthusiasm and cultural fit",
    ],
    "neural network": [
        "layers of interconnected nodes or neurons",
        "forward propagation and activation functions",
        "backpropagation for learning weights",
        "applications in image recognition, NLP, and more",
    ],
    "supervised and unsupervised": [
        "supervised learning uses labeled data",
        "unsupervised learning finds patterns in unlabeled data",
        "classification and regression are supervised tasks",
        "clustering and dimensionality reduction are unsupervised tasks",
    ],
    "confusion matrix": [
        "table showing true positives, false positives, true negatives, false negatives",
        "used to evaluate classification model performance",
        "derived metrics include accuracy, precision, recall",
        "helps identify types of errors the model makes",
    ],
    "gradient descent": [
        "optimization algorithm to minimize loss function",
        "iteratively updates parameters in direction of steepest descent",
        "learning rate controls step size",
        "variants include stochastic, mini-batch, and batch gradient descent",
    ],
    "l1 and l2 regularization": [
        "L1 adds absolute value of weights as penalty, encourages sparsity",
        "L2 adds squared weights as penalty, encourages small weights",
        "L1 can perform feature selection",
        "L2 is also called ridge regression, L1 is lasso",
    ],
    "decision trees": [
        "easy to interpret and visualize",
        "prone to overfitting without pruning",
        "can handle both numerical and categorical data",
        "ensemble methods like random forest improve performance",
    ],
    "convolutional neural network": [
        "uses convolutional layers to detect spatial features",
        "pooling layers reduce dimensionality",
        "learns hierarchical feature representations",
        "effective for image classification and object detection",
    ],
    "backpropagation": [
        "chain rule to compute gradients of loss with respect to weights",
        "forward pass computes output, backward pass computes gradients",
        "gradients flow from output layer back to input layer",
        "enables efficient training of deep neural networks",
    ],
    "recommendation system": [
        "collaborative filtering based on user behavior",
        "content-based filtering using item features",
        "hybrid approaches combining both methods",
        "cold start problem and scalability considerations",
    ],
    "transformer": [
        "self-attention mechanism captures long-range dependencies",
        "parallel processing unlike sequential RNNs",
        "positional encoding to preserve sequence order",
        "better at handling long sequences than RNNs",
    ],
    "dropout": [
        "randomly deactivates neurons during training",
        "prevents co-adaptation of neurons",
        "acts as ensemble of sub-networks",
        "dropped neurons are active during inference with scaled weights",
    ],
    "class imbalance": [
        "oversampling minority class or undersampling majority",
        "SMOTE for synthetic sample generation",
        "using appropriate metrics like F1 or AUC instead of accuracy",
        "cost-sensitive learning with class weights",
    ],
    "strengths and weaknesses": [
        "honest self-assessment with specific examples",
        "strengths relevant to the role",
        "weaknesses framed with improvement plan",
        "self-awareness and growth mindset",
    ],
    "disagreement with teammate": [
        "active listening to understand their perspective",
        "focusing on the issue not the person",
        "finding common ground and compromise",
        "professional communication and respect",
    ],
    "failed at something": [
        "honest description of the failure",
        "taking responsibility and accountability",
        "specific lessons learned from the experience",
        "how it changed approach going forward",
    ],
    "critical bug": [
        "assess severity and impact immediately",
        "communicate with stakeholders transparently",
        "prioritize fix and consider rollback options",
        "post-mortem to prevent recurrence",
    ],
    "complex technical concept": [
        "use analogies and simple language",
        "avoid jargon, focus on the why not just the how",
        "use visuals or examples to illustrate",
        "check understanding and invite questions",
    ],
}

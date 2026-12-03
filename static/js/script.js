
"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

    // LOADING SCREEN
    const loader = $("#loader");

    function hideLoader() {
        loader?.classList.add("hidden");
    }

    window.addEventListener("load", () => {
        window.setTimeout(hideLoader, 450);
    }, { once: true });

    // Fallback: never leave the visitor trapped on the loading screen.
    window.setTimeout(hideLoader, 3000);

    // SCROLL PROGRESS AND HEADER
    const progressBar = $("#progressBar");
    const header = $("#header");

    function updateScroll() {
        const scrollable =
            document.documentElement.scrollHeight - window.innerHeight;
        const progress = scrollable > 0
            ? (window.scrollY / scrollable) * 100
            : 0;

        if (progressBar) progressBar.style.width = `${progress}%`;
        header?.classList.toggle("scrolled", window.scrollY > 40);
    }

    window.addEventListener("scroll", updateScroll, { passive: true });
    updateScroll();

    // MOBILE NAVIGATION
    const menuToggle = $("#menuToggle");
    const nav = $("#nav");

    function closeMenu() {
        nav?.classList.remove("active");
        menuToggle?.classList.remove("active");
        menuToggle?.setAttribute("aria-expanded", "false");
    }

    menuToggle?.addEventListener("click", () => {
        const isOpen = nav?.classList.toggle("active") ?? false;
        menuToggle.classList.toggle("active", isOpen);
        menuToggle.setAttribute("aria-expanded", String(isOpen));
    });

    $$("#nav a").forEach(link => link.addEventListener("click", closeMenu));

    document.addEventListener("click", event => {
        if (
            nav &&
            menuToggle &&
            !nav.contains(event.target) &&
            !menuToggle.contains(event.target)
        ) {
            closeMenu();
        }
    });

    // THEME SWITCH
    const themeToggle = $("#themeToggle");
    const themeIcon = $("#themeIcon");

    function applyTheme(theme) {
        const safeTheme = theme === "light" ? "light" : "dark";
        document.documentElement.dataset.theme = safeTheme;

        if (themeIcon) {
            themeIcon.textContent = safeTheme === "light" ? "☀" : "◐";
        }

        try {
            localStorage.setItem("negdiff-theme", safeTheme);
        } catch (_) {}
    }

    let savedTheme = "dark";

    try {
        savedTheme = localStorage.getItem("negdiff-theme") || "dark";
    } catch (_) {}

    applyTheme(savedTheme);

    themeToggle?.addEventListener("click", () => {
        const nextTheme =
            document.documentElement.dataset.theme === "light" ? "dark" : "light";
        applyTheme(nextTheme);
    });

    // REVEAL ANIMATIONS
    const revealElements = $$(".reveal");

    if ("IntersectionObserver" in window) {
        const revealObserver = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("visible");
                    revealObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });

        revealElements.forEach(element => revealObserver.observe(element));
    } else {
        revealElements.forEach(element => element.classList.add("visible"));
    }

    // PROJECT SEARCH AND FILTERS
    const projectSearch = $("#projectSearch");
    const projectCards = $$(".project-card");
    const filterButtons = $$(".filter");
    const projectCount = $("#projectCount");
    let activeFilter = "all";

    function filterProjects() {
        const search = (projectSearch?.value || "").trim().toLowerCase();
        let visibleCount = 0;

        projectCards.forEach(card => {
            const category = card.dataset.category || "";
            const text = card.textContent.toLowerCase();

            const matchesCategory =
                activeFilter === "all" || category === activeFilter;
            const matchesSearch = !search || text.includes(search);
            const visible = matchesCategory && matchesSearch;

            card.hidden = !visible;
            if (visible) visibleCount++;
        });

        if (projectCount) {
            projectCount.textContent =
                `${visibleCount} PROJECT${visibleCount === 1 ? "" : "S"}`;
        }
    }

    filterButtons.forEach(button => {
        button.addEventListener("click", () => {
            activeFilter = button.dataset.filter || "all";

            filterButtons.forEach(item => {
                const selected = item === button;
                item.classList.toggle("active", selected);
                item.setAttribute("aria-pressed", String(selected));
            });

            filterProjects();
        });

        button.setAttribute(
            "aria-pressed",
            String(button.classList.contains("active"))
        );
    });

    projectSearch?.addEventListener("input", filterProjects);
    filterProjects();

    // SCIENTIFIC CALCULATOR
    // Safe parser: does not use eval() or Function().
    const expressionDisplay = $("#calcExpression");
    const resultDisplay = $("#calcDisplay");
    const calcKeys = $(".calc-keys");
    const angleMode = $("#angleMode");
    const calcHistory = $("#calcHistory");
    const clearHistoryButton = $("#clearCalcHistory");

    let expression = "";
    let degrees = true;
    let history = [];

    function displayExpression(value = expression || "Ready") {
        if (expressionDisplay) expressionDisplay.textContent = value;
    }

    function displayResult(value) {
        if (resultDisplay) resultDisplay.textContent = String(value);
    }

    function clearCalculator() {
        expression = "";
        displayExpression();
        displayResult("0");
    }

    function factorial(value) {
        if (!Number.isInteger(value) || value < 0 || value > 170) {
            throw new Error("Invalid factorial");
        }

        let result = 1;
        for (let i = 2; i <= value; i++) result *= i;
        return result;
    }

    function tokenize(source) {
        const tokens = [];
        let index = 0;

        while (index < source.length) {
            const remaining = source.slice(index);

            if (/^\s+/.test(remaining)) {
                index += remaining.match(/^\s+/)[0].length;
                continue;
            }

            const number = remaining.match(
                /^(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?/i
            );

            if (number) {
                tokens.push({ type: "number", value: Number(number[0]) });
                index += number[0].length;
                continue;
            }

            const identifier = remaining.match(/^[a-z]+/i);

            if (identifier) {
                tokens.push({
                    type: "identifier",
                    value: identifier[0].toLowerCase()
                });
                index += identifier[0].length;
                continue;
            }

            const character = source[index];

            if ("+-*/^()%!".includes(character)) {
                tokens.push({ type: character, value: character });
                index++;
                continue;
            }

            throw new Error("Invalid character");
        }

        return tokens;
    }

    function calculate(source) {
        const tokens = tokenize(source);
        let position = 0;

        function peek() {
            return tokens[position];
        }

        function consume(type) {
            if (peek()?.type !== type) {
                throw new Error("Unexpected expression");
            }
            return tokens[position++];
        }

        function parsePrimary() {
            const token = peek();
            if (!token) throw new Error("Incomplete expression");

            if (token.type === "number") {
                position++;
                return token.value;
            }

            if (token.type === "(") {
                position++;
                const value = parseAdditive();
                consume(")");
                return value;
            }

            if (token.type === "identifier") {
                position++;
                const name = token.value;

                if (name === "pi") return Math.PI;
                if (name === "e") return Math.E;

                consume("(");
                const argument = parseAdditive();
                consume(")");

                const angle = degrees ? argument * Math.PI / 180 : argument;

                const functions = {
                    sin: () => Math.sin(angle),
                    cos: () => Math.cos(angle),
                    tan: () => Math.tan(angle),
                    sqrt: () => Math.sqrt(argument),
                    log: () => Math.log10(argument),
                    ln: () => Math.log(argument)
                };

                if (!functions[name]) throw new Error("Unknown function");
                return functions[name]();
            }

            throw new Error("Invalid value");
        }

        function parseUnary() {
            if (peek()?.type === "+") {
                position++;
                return parseUnary();
            }

            if (peek()?.type === "-") {
                position++;
                return -parseUnary();
            }

            return parsePrimary();
        }

        function parsePower() {
            let value = parseUnary();

            if (peek()?.type === "^") {
                position++;
                value = Math.pow(value, parsePower());
            }

            return value;
        }

        function parsePostfix() {
            let value = parsePower();

            while (peek()?.type === "!" || peek()?.type === "%") {
                const operator = tokens[position++].type;
                value = operator === "!" ? factorial(value) : value / 100;
            }

            return value;
        }

        function parseMultiplicative() {
            let value = parsePostfix();

            while (peek()?.type === "*" || peek()?.type === "/") {
                const operator = tokens[position++].type;
                const right = parsePostfix();
                value = operator === "*" ? value * right : value / right;
            }

            return value;
        }

        function parseAdditive() {
            let value = parseMultiplicative();

            while (peek()?.type === "+" || peek()?.type === "-") {
                const operator = tokens[position++].type;
                const right = parseMultiplicative();
                value = operator === "+" ? value + right : value - right;
            }

            return value;
        }

        if (!tokens.length) throw new Error("Empty expression");

        const result = parseAdditive();

        if (position !== tokens.length) throw new Error("Invalid expression");
        if (!Number.isFinite(result)) throw new Error("Math error");

        return Number.parseFloat(result.toPrecision(12));
    }

    function renderHistory() {
        if (!calcHistory) return;

        calcHistory.replaceChildren();

        if (!history.length) {
            const empty = document.createElement("li");
            empty.className = "history-empty";
            empty.textContent = "Your calculations will appear here.";
            calcHistory.appendChild(empty);
            return;
        }

        history.forEach(item => {
            const entry = document.createElement("li");
            const expressionText = document.createElement("span");
            const resultText = document.createElement("strong");

            expressionText.textContent = item.expression;
            resultText.textContent = `= ${item.result}`;

            entry.append(expressionText, resultText);
            entry.title = "Click to reuse this calculation";

            entry.addEventListener("click", () => {
                expression = item.expression;
                displayExpression();
                displayResult(item.result);
            });

            calcHistory.appendChild(entry);
        });
    }

    function addHistory(original, result) {
        history.unshift({ expression: original, result });
        history = history.slice(0, 8);
        renderHistory();
    }

    function calculateCurrent() {
        if (!expression.trim()) return;

        const original = expression;

        try {
            const result = calculate(original);
            displayExpression(`${original} =`);
            displayResult(result);
            addHistory(original, result);
            expression = String(result);
        } catch (_) {
            displayExpression("Invalid expression");
            displayResult("Error");
        }
    }

    function appendValue(value) {
        if (!value) return;

        if (resultDisplay?.textContent === "Error") clearCalculator();

        expression += value;
        displayExpression();
    }

    calcKeys?.addEventListener("click", event => {
        const button = event.target.closest("button");
        if (!button) return;

        if (button.dataset.action === "clear") {
            clearCalculator();
            return;
        }

        if (button.dataset.action === "backspace") {
            expression = expression.slice(0, -1);
            displayExpression();
            return;
        }

        if (button.dataset.action === "equals") {
            calculateCurrent();
            return;
        }

        appendValue(button.dataset.value);
    });

    angleMode?.addEventListener("click", () => {
        degrees = !degrees;
        angleMode.textContent = degrees ? "DEG" : "RAD";
        angleMode.setAttribute(
            "aria-label",
            degrees ? "Degree mode" : "Radian mode"
        );
    });

    clearHistoryButton?.addEventListener("click", () => {
        history = [];
        renderHistory();
    });

    document.addEventListener("keydown", event => {
        const target = event.target;

        if (
            target instanceof HTMLInputElement ||
            target instanceof HTMLTextAreaElement ||
            target?.isContentEditable
        ) return;

        if (event.key === "Enter" && expression) {
            event.preventDefault();
            calculateCurrent();
        }

        if (event.key === "Escape") clearCalculator();
        if (/^[0-9.+\-*/()%]$/.test(event.key)) appendValue(event.key);
        if (event.key === "^") appendValue("^");

        if (event.key === "Backspace" && expression) {
            expression = expression.slice(0, -1);
            displayExpression();
        }
    });

    renderHistory();

    // ROTATING FIELD NOTES
    const quotes = [
        "Good work is built through curiosity, patience, and iteration.",
        "A problem understood is already partly solved.",
        "Build small. Test honestly. Improve deliberately.",
        "Consistency creates progress that motivation cannot guarantee."
    ];

    let quoteIndex = 0;
    const rotatingQuote = $("#rotatingQuote");
    const quoteCounter = $("#quoteIndex");
    const nextQuote = $("#nextQuote");

    function showQuote() {
        if (rotatingQuote) rotatingQuote.textContent = quotes[quoteIndex];

        if (quoteCounter) {
            quoteCounter.textContent =
                `NOTE ${String(quoteIndex + 1).padStart(2, "0")} / ${String(quotes.length).padStart(2, "0")}`;
        }
    }

    nextQuote?.addEventListener("click", () => {
        quoteIndex = (quoteIndex + 1) % quotes.length;
        showQuote();
    });

    showQuote();

    // COPY EMAIL
    const copyEmail = $("#copyEmail");
    const contactEmail = $("#contactEmail");
    const copyFeedback = $("#copyFeedback");

    copyEmail?.addEventListener("click", async () => {
        const email = contactEmail?.textContent
            .replace("↗", "")
            .trim();

        if (!email) return;

        try {
            await navigator.clipboard.writeText(email);

            if (copyFeedback) {
                copyFeedback.textContent = "Email address copied successfully.";
            }

            copyEmail.textContent = "COPIED ✓";
        } catch (_) {
            if (copyFeedback) {
                copyFeedback.textContent = `Copy unavailable. Email: ${email}`;
            }
        }

        window.setTimeout(() => {
            copyEmail.textContent = "COPY EMAIL";
        }, 2200);
    });

    // CURRENT YEAR
    const currentYear = $("#currentYear");

    if (currentYear) {
        currentYear.textContent = new Date().getFullYear();
    }
});

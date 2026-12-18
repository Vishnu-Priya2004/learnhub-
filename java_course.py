TITLE = "Java Programming for Beginners"
DESCRIPTION = ("Learn Java fundamentals, object-oriented programming, exception handling, collections, "
               "and problem-solving techniques.")

LESSONS = [
    ("1. Java Fundamentals", """Java is compiled to bytecode, which the Java Virtual Machine (JVM) runs on any platform ("write once, run anywhere").

Your first program:

public class Hello {
    public static void main(String[] args) {
        System.out.println("Hello, Java!");
    }
}

Primitive types: byte, short, int, long, float, double, char, boolean.  String is a class, not a primitive.
Fields get default values (int = 0, boolean = false, objects = null); local variables must be assigned before use.

Operators: + - * / %  (int / int gives an int: 10 / 4 == 2), comparison (== != < >), logical (&& || !).
Control flow:
  if / else if / else, switch, for, while, do-while, break, continue.

Arrays: int[] nums = {4, 8, 15};  nums.length is the size; indexes start at 0.
Strings: compare contents with equals(), not ==.  "5" + 3 + 2 gives "532" (left-to-right concatenation)."""),
    ("2. Object-Oriented Programming", """A class is a blueprint; an object is an instance of it.

public class Student {
    private String name;          // encapsulation: data is private
    private int marks;

    public Student(String name, int marks) {   // constructor
        this.name = name;
        this.marks = marks;
    }
    public String getName() { return name; }
    public int getMarks() { return marks; }
    public void setMarks(int marks) {
        if (marks >= 0 && marks <= 100) this.marks = marks;
    }
}

The four pillars:
- Encapsulation: hide state behind private fields and getters/setters.
- Inheritance: class Dog extends Animal { ... }  (a class can extend only ONE class).
- Polymorphism: same call, different behaviour (method overriding, overloading).
- Abstraction: abstract classes and interfaces describe WHAT, not HOW.

Interfaces: interface Shape { double area(); }  A class can implement many interfaces.
Keywords to know: this, super, static, final, @Override."""),
    ("3. Exception Handling", """An exception is an event that disrupts normal flow.

try {
    int x = Integer.parseInt("abc");
} catch (NumberFormatException e) {
    System.out.println("Not a number: " + e.getMessage());
} finally {
    System.out.println("Always runs");   // cleanup
}

Checked exceptions (e.g. IOException) must be caught or declared with `throws`.
Unchecked exceptions (RuntimeException and subclasses: NullPointerException, ArithmeticException,
ArrayIndexOutOfBoundsException) need not be declared.

Throw your own:  throw new IllegalArgumentException("age must be positive");
Custom exception:  class InsufficientFundsException extends Exception { ... }
try-with-resources closes files automatically:  try (Scanner sc = new Scanner(System.in)) { ... }

Best practice: catch specific exceptions, never swallow them silently, and clean up in finally."""),
    ("4. Collections Framework", """Arrays have a fixed size. Collections grow dynamically.

List  (ordered, duplicates allowed): ArrayList, LinkedList
Set   (no duplicates): HashSet, TreeSet (sorted), LinkedHashSet (insertion order)
Map   (key -> value): HashMap, TreeMap, LinkedHashMap
Queue / Deque: ArrayDeque, PriorityQueue

import java.util.*;

List<String> names = new ArrayList<>();
names.add("Asha"); names.add("Ravi");
for (String n : names) System.out.println(n);

Map<String, Integer> marks = new HashMap<>();
marks.put("Asha", 91);
int m = marks.getOrDefault("Ravi", 0);

Set<Integer> unique = new HashSet<>(Arrays.asList(1, 2, 2, 3));   // {1, 2, 3}

Use generics (List<String>) for type safety. Sort with Collections.sort(list) or list.sort(comparator).
ArrayList.get(i) is O(1); HashMap get/put are O(1) on average."""),
    ("5. Problem-Solving Techniques", """A simple approach for any problem:
1. Understand: restate the problem, note inputs, outputs and constraints.
2. Work through small examples by hand, including edge cases (empty input, one element, duplicates).
3. Plan before coding: pseudocode, choose a data structure.
4. Code it, then test with your examples.
5. Improve: can it be faster? Cleaner?

Common patterns:
- Counting with a HashMap (frequency of characters or words)
- Two pointers on sorted data (e.g. reverse a string, find a pair with a given sum)
- Binary search on sorted arrays: O(log n)
- Recursion with a base case (factorial, Fibonacci, tree traversal)

Example: reverse a string
String reverse(String s) {
    StringBuilder sb = new StringBuilder();
    for (int i = s.length() - 1; i >= 0; i--) sb.append(s.charAt(i));
    return sb.toString();
}

Big-O quick guide: O(1) constant, O(log n) binary search, O(n) one loop, O(n log n) good sorting, O(n^2) nested loops."""),
]

QUIZ = dict(title="Java Basics Assessment", description="Covers fundamentals, OOP, exceptions, collections and problem solving.",
            time_limit_min=15, pass_percent=60, max_attempts=3, negative_marking=0.25)


def o(*pairs):
    return [(t, c) for t, c in pairs]


# (type, difficulty, points, text, options[(text, correct)], explanation)
QUESTIONS = [
    ("single", "easy", 1, "Which method is the entry point of a Java program?",
     o(("public static void main(String[] args)", True), ("public void start()", False), ("static int run()", False), ("void init(String[] a)", False)),
     "The JVM starts execution at public static void main(String[] args)."),
    ("single", "easy", 1, "Which of these is NOT a primitive type in Java?",
     o(("String", True), ("int", False), ("boolean", False), ("char", False)),
     "String is a class. The eight primitives are byte, short, int, long, float, double, char and boolean."),
    ("single", "easy", 1, "What is the default value of an int instance variable?",
     o(("0", True), ("null", False), ("1", False), ("Undefined (compile error)", False)),
     "Fields of numeric types default to 0. Local variables have no default."),
    ("truefalse", "easy", 1, "Java is platform independent because source code is compiled to bytecode that runs on the JVM.",
     o(("True", True), ("False", False)), "Bytecode runs on any machine that has a JVM."),
    ("single", "medium", 1, "What does the expression 10 / 4 evaluate to when both operands are int?",
     o(("2", True), ("2.5", False), ("3", False), ("2.0", False)), "Integer division discards the fractional part."),
    ("single", "hard", 2, 'What is printed by System.out.println("5" + 3 + 2);',
     o(("532", True), ("10", False), ("82", False), ("Compile error", False)),
     'Evaluation is left to right: "5" + 3 gives "53", then + 2 gives "532".'),
    ("single", "medium", 1, "Which OOP principle is achieved by using private fields with public getters and setters?",
     o(("Encapsulation", True), ("Inheritance", False), ("Polymorphism", False), ("Recursion", False)),
     "Encapsulation hides internal state and exposes controlled access."),
    ("multiple", "medium", 2, "Which of the following are pillars of object-oriented programming?",
     o(("Encapsulation", True), ("Inheritance", True), ("Polymorphism", True), ("Abstraction", True), ("Compilation", False), ("Serialization", False)),
     "The four pillars are encapsulation, inheritance, polymorphism and abstraction."),
    ("single", "medium", 1, "Which keyword is used to inherit from a class?",
     o(("extends", True), ("implements", False), ("inherits", False), ("super", False)),
     "A class uses extends for a superclass and implements for interfaces."),
    ("truefalse", "medium", 1, "A Java class can extend more than one class.",
     o(("True", False), ("False", True)), "Java has single inheritance for classes; multiple interfaces can be implemented."),
    ("single", "medium", 1, "Which block executes whether or not an exception is thrown?",
     o(("finally", True), ("catch", False), ("throws", False), ("else", False)), "finally is used for cleanup."),
    ("single", "hard", 2, "Which of these is a checked exception?",
     o(("IOException", True), ("NullPointerException", False), ("ArithmeticException", False), ("ArrayIndexOutOfBoundsException", False)),
     "IOException must be caught or declared. The others are unchecked (RuntimeException subclasses)."),
    ("short", "easy", 1, "Which keyword is used to manually throw an exception?",
     o(("throw", True)), "throw raises an exception object; throws declares it in a method signature."),
    ("single", "medium", 1, "Which collection does not allow duplicate elements?",
     o(("HashSet", True), ("ArrayList", False), ("LinkedList", False), ("ArrayDeque", False)), "A Set stores unique elements."),
    ("multiple", "medium", 2, "Which of these classes implement the List interface?",
     o(("ArrayList", True), ("LinkedList", True), ("HashMap", False), ("HashSet", False)), "HashMap is a Map and HashSet is a Set."),
    ("single", "easy", 1, "Which collection stores key-value pairs?",
     o(("HashMap", True), ("ArrayList", False), ("HashSet", False), ("PriorityQueue", False)), "Map implementations store key-value pairs."),
    ("short", "medium", 1, "Which String method should you use to compare the contents of two strings?",
     o(("equals", True), ("equals()", True)), "== compares references; equals() compares content."),
    ("single", "hard", 2, "What is the time complexity of binary search on a sorted array of n elements?",
     o(("O(log n)", True), ("O(n)", False), ("O(n log n)", False), ("O(1)", False)), "Each step halves the search range."),
]

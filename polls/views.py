import logging
from time import perf_counter

from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views import generic

from mysite import telemetry
from .models import Choice, Question


logger = logging.getLogger(__name__)


class IndexView(generic.ListView):
    template_name = 'polls/index.html'
    context_object_name = 'latest_question_list'

    def get_queryset(self):
        """
        Return the last five published questions.
        """
        return Question.objects.filter(
            pub_date__lte=timezone.now()
        ).order_by('-pub_date')[:5]


class DetailView(generic.DetailView):
    model = Question
    template_name = 'polls/detail.html'

    def get_queryset(self):
        """
        Excludes any questions that aren't published yet.
        """
        return Question.objects.filter(
            pub_date__lte=timezone.now()
        )


class ResultsView(generic.DetailView):
    model = Question
    template_name = 'polls/results.html'


def vote(request, question_id):
    start_time = perf_counter()

    question = get_object_or_404(Question, pk=question_id)

    try:
        selected_choice = question.choice_set.get(
            pk=request.POST['choice']
        )

    except (KeyError, Choice.DoesNotExist):
        telemetry.get_instrument("vote_errors_counter").add(
            1,
            attributes={
                "question_id": str(question.id),
            },
        )

        telemetry.get_instrument("vote_duration_histogram").record(
            perf_counter() - start_time,
            attributes={
                "status": "error",
            },
        )

        logger.warning(
            "Invalid vote attempt: question_id=%s",
            question.id,
        )

        return render(request, 'polls/detail.html', {
            'question': question,
            'error_message': "You didn't select a choice.",
        })

    # Własny span - zapis głosu
    with telemetry.get_instrument("tracer").start_as_current_span(
        "vote.save"
    ) as span:

        span.set_attribute("poll.question_id", question.id)
        span.set_attribute("poll.choice_id", selected_choice.id)

        selected_choice.votes += 1
        selected_choice.save()

    telemetry.get_instrument("votes_counter").add(
        1,
        attributes={
            "question_id": str(question.id),
        },
    )

    telemetry.get_instrument("vote_duration_histogram").record(
        perf_counter() - start_time,
        attributes={
            "status": "success",
        },
    )

    logger.info(
        "Vote successfully submitted: question_id=%s choice_id=%s",
        question.id,
        selected_choice.id,
    )

    return HttpResponseRedirect(
        reverse('polls:results', args=(question.id,))
    )
